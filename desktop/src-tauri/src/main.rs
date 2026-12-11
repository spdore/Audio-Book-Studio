#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]
mod engine;
use engine::{Engine, Failure};
use fs2::FileExt;
use std::{
    fs::{self, File, OpenOptions},
    io,
    net::{Ipv4Addr, TcpListener},
    sync::{
        atomic::{AtomicBool, AtomicU16, Ordering},
        Arc, Mutex,
    },
    time::Duration,
};
use tauri::webview::{DownloadEvent, NewWindowResponse};
use tauri::{Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

#[derive(Default)]
struct Host {
    port: AtomicU16,
    closed: AtomicBool,
    child: Mutex<Option<Engine>>,
    lock: Mutex<Option<File>>,
}

fn launch_page() -> &'static str {
    if cfg!(target_os = "windows") {
        "http://tauri.localhost/index.html"
    } else {
        "tauri://localhost/index.html"
    }
}
fn is_launch_page(u: &Url) -> bool {
    let base = Url::parse(launch_page()).expect("static startup URL");
    u.scheme() == base.scheme()
        && u.host_str() == base.host_str()
        && u.port() == base.port()
        && u.username().is_empty()
        && u.password().is_none()
        && (u.path() == "/index.html" || u.path() == "/")
        && u.query().is_none()
}
fn owns(u: &Url, port: u16) -> bool {
    port != 0
        && u.scheme() == "http"
        && u.host_str() == Some("127.0.0.1")
        && u.port() == Some(port)
        && u.username().is_empty()
        && u.password().is_none()
}
// WKWebView cancels <a download> unless an explicit download handler is installed.
fn valid_download(url: &Url, port: u16) -> bool {
    if url.scheme() == "blob" {
        return Url::parse(url.path()).is_ok_and(|origin| owns(&origin, port));
    }
    owns(url, port) && url.path().starts_with("/media/exports/")
}
fn download_destination(
    dir: &std::path::Path,
    suggested: &std::path::Path,
) -> Option<std::path::PathBuf> {
    let filename = suggested.file_name()?.to_str()?;
    if filename.starts_with('.')
        || filename.contains(['/', '\\', ':'])
        || filename.chars().any(char::is_control)
    {
        return None;
    }
    let stem = std::path::Path::new(filename).file_stem()?.to_str()?;
    let ext = std::path::Path::new(filename)
        .extension()?
        .to_str()?
        .to_ascii_lowercase();
    if !matches!(ext.as_str(), "txt" | "json" | "wav" | "m4b" | "mp3") {
        return None;
    }
    if !dir.is_absolute() || fs::create_dir_all(dir).is_err() {
        return None;
    }
    for n in 0..1000 {
        let path = if n == 0 {
            dir.join(filename)
        } else {
            dir.join(format!("{stem} ({n}).{ext}"))
        };
        if !path.try_exists().ok()? {
            return Some(path);
        }
    }
    None
}
fn fail(window: &WebviewWindow, state: &Host, error: Failure) {
    state.port.store(0, Ordering::Release);
    drop(state.child.lock().unwrap().take());
    if !state.closed.load(Ordering::Acquire) {
        let u = Url::parse(&format!("{}#{}", launch_page(), error.code()))
            .expect("static failure code");
        let _ = window.navigate(u);
    }
}

fn launch(window: &WebviewWindow, host: &Host) -> Result<(), Failure> {
    let paths = window.app_handle().path();
    let conf = paths.app_config_dir().map_err(|_| Failure::Storage)?;
    fs::create_dir_all(&conf).map_err(|_| Failure::Storage)?;
    let lock = OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(conf.join("desktop.lock"))
        .map_err(|_| Failure::Storage)?;
    match FileExt::try_lock_exclusive(&lock) {
        Ok(()) => (),
        Err(e)
            if e.kind() == io::ErrorKind::WouldBlock
                || e.raw_os_error() == fs2::lock_contended_error().raw_os_error() =>
        {
            return Err(Failure::Instance)
        }
        Err(_) => return Err(Failure::Storage),
    }
    *host.lock.lock().unwrap() = Some(lock);
    let port = engine::stored_port(&conf)?;
    // Never write to a legacy browser library that another process may own.
    let data = engine::data_root(paths.app_data_dir().map_err(|_| Failure::Storage)?);
    fs::create_dir_all(&data).map_err(|_| Failure::Storage)?;
    let engine = engine::engine_path()?;
    let rx = {
        let mut guard = host.child.lock().unwrap();
        if host.closed.load(Ordering::Acquire) {
            return Ok(());
        }
        let (child, rx) = Engine::start(&engine, &data, port)?;
        *guard = Some(child);
        rx
    };
    let reported = match rx.recv_timeout(Duration::from_secs(60)) {
        // Only after our child exits without a handshake, distinguish a busy port.
        // A preliminary bind would incorrectly reject immediate relaunches in TIME_WAIT.
        Ok(Err(Failure::Engine))
            if port != 0 && TcpListener::bind((Ipv4Addr::LOCALHOST, port)).is_err() =>
        {
            return Err(Failure::Port)
        }
        Ok(result) => result?,
        Err(std::sync::mpsc::RecvTimeoutError::Timeout) => return Err(Failure::Timeout),
        Err(_) => return Err(Failure::Engine),
    };
    if host.closed.load(Ordering::Acquire) {
        return Ok(());
    }
    if !host
        .child
        .lock()
        .unwrap()
        .as_mut()
        .is_some_and(|p| p.alive())
    {
        return Err(Failure::Engine);
    }
    engine::remember_port(&conf, reported)?;
    let url = Url::parse(&format!("http://127.0.0.1:{reported}/?native=1"))
        .map_err(|_| Failure::Origin)?;
    host.port.store(reported, Ordering::Release);
    window.navigate(url).map_err(|_| Failure::Engine)?;
    // If the engine exits, revoke navigation and show an offline local error page.
    while !host.closed.load(Ordering::Acquire) {
        std::thread::sleep(Duration::from_millis(350));
        if !host
            .child
            .lock()
            .unwrap()
            .as_mut()
            .is_some_and(|p| p.alive())
        {
            return Err(Failure::Engine);
        }
    }
    Ok(())
}

fn main() {
    let host = Arc::new(Host::default());
    let setup_host = host.clone();
    let app = tauri::Builder::default()
        .setup(move |app| {
            let policy = setup_host.clone();
            let download_policy = setup_host.clone();
            let window = WebviewWindowBuilder::new(app, "studio", WebviewUrl::App("index.html".into()))
                .title("Audiobook Studio")
                .inner_size(1380., 900.)
                .min_inner_size(720., 480.)
                // Keep HTML drag-and-drop/file inputs functional, notably on Windows.
                .disable_drag_drop_handler()
                .on_navigation(move |url| {
                    is_launch_page(url) || owns(url, policy.port.load(Ordering::Acquire))
                })
                .on_new_window(|_, _| NewWindowResponse::Deny)
                .on_download(move |webview, event| {
                    match event {
                        DownloadEvent::Requested { url, destination } => {
                            if !valid_download(&url, download_policy.port.load(Ordering::Acquire)) { return false; }
                            let paths = webview.app_handle().path();
                            let folder = paths.download_dir().or_else(|_| paths.home_dir().map(|d| d.join("Downloads")));
                            if let Ok(dir) = folder {
                                if let Some(path) = download_destination(&dir, destination) {
                                    *destination = path;
                                    return true;
                                }
                            }
                            false
                        }
                        DownloadEvent::Finished { success, .. } => {
                            let message = if success {
                                "if(typeof note==='function'){note(coreText('已存入下载文件夹。','Saved to Downloads.'));}"
                            } else {
                                "if(typeof note==='function'){note(coreText('下载未完成，请重试。','Could not finish the download. Try again.'),true);}"
                            };
                            let _ = webview.eval(message);
                            true
                        }
                        _ => false
                    }
                })
                .build()?;
            let worker = setup_host.clone();
            std::thread::spawn(move || {
                if let Err(e) = launch(&window, &worker) {
                    fail(&window, &worker, e);
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("could not create Audiobook Studio desktop host");
    app.run(move |handle, event| match event {
        RunEvent::Exit => {
            host.closed.store(true, Ordering::Release);
            host.port.store(0, Ordering::Release);
            drop(host.child.lock().unwrap().take());
        }
        RunEvent::WindowEvent {
            label,
            event: tauri::WindowEvent::Destroyed,
            ..
        } if label == "studio" => {
            handle.exit(0);
        }
        _ => (),
    });
}

#[cfg(test)]
mod integration_policy {
    use super::*;
    use std::path::Path;
    #[test]
    fn webview_is_bound_to_its_own_process_and_port() {
        let own = Url::parse("http://127.0.0.1:18327/?native=1#cast").unwrap();
        assert!(owns(&own, 18327) && !owns(&own, 0) && !owns(&own, 18328));
        for u in [
            "http://localhost:18327",
            "https://127.0.0.1:18327",
            "http://u@127.0.0.1:18327",
            "file:///secret",
            "https://example.com",
        ] {
            assert!(!owns(&Url::parse(u).unwrap(), 18327));
        }
        assert!(is_launch_page(&Url::parse(launch_page()).unwrap()));
        assert!(!is_launch_page(
            &Url::parse("http://tauri.localhost.evil/index.html").unwrap()
        ));
    }
    #[test]
    fn file_downloads_check_origin_and_type() {
        for (u, allow) in [
            ("http://127.0.0.1:18327/media/exports/book.m4b", true),
            ("blob:http://127.0.0.1:18327/uuid", true),
            ("blob:http://127.0.0.1:18328/uuid", false),
            ("http://127.0.0.1:18327/api/config", false),
            ("https://example.com/audio.mp3", false),
        ] {
            assert_eq!(valid_download(&Url::parse(u).unwrap(), 18327), allow);
        }
        let dir = std::env::temp_dir().join(format!("abs-download-test-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        fs::write(dir.join("story.txt"), "original").unwrap();
        assert_eq!(
            download_destination(&dir, Path::new("story.txt")).unwrap(),
            dir.join("story (1).txt")
        );
        assert!(download_destination(&dir, Path::new("binary.exe")).is_none());
        assert_eq!(fs::read(dir.join("story.txt")).unwrap(), b"original");
        fs::remove_dir_all(dir).unwrap();
    }
}
