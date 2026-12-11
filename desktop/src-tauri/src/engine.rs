//! Sidecar process, readiness protocol and stable local profile. No shell expansion.
use std::fs::{self, OpenOptions};
use std::io::{self, BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{self, Receiver};
use std::thread;
use std::time::{Duration, Instant};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Failure {
    Instance,
    Executable,
    Storage,
    Port,
    Config,
    Timeout,
    Engine,
    Origin,
}
impl Failure {
    pub fn code(self) -> &'static str {
        match self {
            Self::Instance => "instance",
            Self::Executable => "executable",
            Self::Storage => "storage",
            Self::Port => "port",
            Self::Config => "config",
            Self::Timeout => "timeout",
            Self::Engine => "engine",
            Self::Origin => "origin",
        }
    }
}

fn parse_port(s: &str) -> Option<u16> {
    let port = s.parse::<u16>().ok()?;
    (port >= 1024 && port.to_string() == s).then_some(port)
}
pub fn handshake(line: &str, requested: u16) -> Result<u16, Failure> {
    let port = line
        .trim_end_matches(['\r', '\n'])
        .strip_prefix("http://127.0.0.1:")
        .and_then(parse_port)
        .ok_or(Failure::Origin)?;
    if requested != 0 && port != requested {
        return Err(Failure::Origin);
    }
    Ok(port)
}
pub fn stored_port(config: &Path) -> Result<u16, Failure> {
    match fs::read_to_string(config.join("local-port")) {
        Ok(s) => parse_port(s.trim_end_matches(['\n', '\r'])).ok_or(Failure::Config),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(0),
        Err(_) => Err(Failure::Storage),
    }
}
// Caller holds the per-profile lock. Never replace a valid, established origin.
pub fn remember_port(config: &Path, port: u16) -> Result<(), Failure> {
    match stored_port(config)? {
        0 => {
            let tmp = config.join("local-port.pending");
            let mut f = OpenOptions::new()
                .write(true)
                .truncate(true)
                .create(true)
                .open(&tmp)
                .map_err(|_| Failure::Storage)?;
            writeln!(f, "{port}")
                .and_then(|_| f.sync_all())
                .map_err(|_| Failure::Storage)?;
            drop(f);
            fs::rename(tmp, config.join("local-port")).map_err(|_| Failure::Storage)
        }
        n if n == port => Ok(()),
        _ => Err(Failure::Config),
    }
}
pub fn data_root(native: PathBuf) -> PathBuf {
    native.join("library")
}
pub fn engine_path() -> Result<PathBuf, Failure> {
    let path = if let Some(path) = std::env::var_os("STUDIO_DESKTOP_ENGINE") {
        PathBuf::from(path)
    } else {
        std::env::current_exe()
            .map_err(|_| Failure::Executable)?
            .with_file_name(if cfg!(windows) {
                "studio-engine.exe"
            } else {
                "studio-engine"
            })
    };
    if path.is_absolute() && path.is_file() {
        Ok(path)
    } else {
        Err(Failure::Executable)
    }
}

pub struct Engine {
    child: Child,
    #[cfg(windows)]
    job: winjob::Job,
}
impl Engine {
    pub fn start(
        program: &Path,
        data: &Path,
        port: u16,
    ) -> Result<(Self, Receiver<Result<u16, Failure>>), Failure> {
        let mut cmd = Command::new(program);
        cmd.arg("--data")
            .arg(data)
            .arg("--port")
            .arg(port.to_string())
            .arg("--no-browser")
            .env("STUDIO_DESKTOP_PARENT_PIPE", "1")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        #[cfg(unix)]
        {
            use std::os::unix::process::CommandExt;
            cmd.process_group(0);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        let mut child = cmd.spawn().map_err(|_| Failure::Executable)?;
        #[cfg(windows)]
        let job = match winjob::Job::contain(&child) {
            Ok(job) => job,
            Err(_) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(Failure::Executable);
            }
        };
        let stdout = child.stdout.take().expect("piped engine stdout");
        let (tx, rx) = mpsc::channel();
        thread::spawn(move || {
            let mut reader = BufReader::new(stdout);
            // Only accept the child's own first, bounded line; never probe arbitrary ports.
            let mut line = String::new();
            let result = match (&mut reader).take(96).read_line(&mut line) {
                Ok(0) | Err(_) => Err(Failure::Engine),
                Ok(_) if line.len() < 96 && line.ends_with('\n') => handshake(&line, port),
                _ => Err(Failure::Origin),
            };
            let _ = tx.send(result);
            let _ = io::copy(&mut reader, &mut io::sink());
        });
        Ok((
            Self {
                child,
                #[cfg(windows)]
                job,
            },
            rx,
        ))
    }
    pub fn alive(&mut self) -> bool {
        matches!(self.child.try_wait(), Ok(None))
    }
}
impl Drop for Engine {
    fn drop(&mut self) {
        // A piped EOF lets the packaged Python engine cancel work and flush.
        drop(self.child.stdin.take());
        let deadline = Instant::now() + Duration::from_millis(900);
        while self.alive() && Instant::now() < deadline {
            thread::sleep(Duration::from_millis(30));
        }
        // A render may have launched FFmpeg, TTS or a one-file bootloader child.
        // Kill the whole owned group/job, not just the top-level executable.
        #[cfg(unix)]
        {
            extern "C" {
                fn kill(pid: i32, sig: i32) -> i32;
            }
            unsafe {
                kill(-(self.child.id() as i32), 9);
            }
        }
        #[cfg(windows)]
        self.job.terminate();
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

#[cfg(windows)]
mod winjob {
    use std::{io, mem, os::windows::io::AsRawHandle, process::Child};
    use windows_sys::Win32::{
        Foundation::{CloseHandle, HANDLE},
        System::JobObjects::*,
    };
    pub struct Job(HANDLE);
    // Owned OS handle; all Rust access to its associated process is serialized.
    unsafe impl Send for Job {}
    impl Job {
        pub fn contain(child: &Child) -> io::Result<Self> {
            unsafe {
                let handle = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if handle.is_null() {
                    return Err(io::Error::last_os_error());
                }
                let job = Self(handle);
                let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = mem::zeroed();
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                if SetInformationJobObject(
                    handle,
                    JobObjectExtendedLimitInformation,
                    &info as *const _ as *const _,
                    mem::size_of_val(&info) as u32,
                ) == 0
                    || AssignProcessToJobObject(handle, child.as_raw_handle()) == 0
                {
                    return Err(io::Error::last_os_error());
                }
                Ok(job)
            }
        }
        pub fn terminate(&self) {
            unsafe {
                TerminateJobObject(self.0, 1);
            }
        }
    }
    impl Drop for Job {
        fn drop(&mut self) {
            unsafe {
                CloseHandle(self.0);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_own_canonical_loopback() {
        assert_eq!(handshake("http://127.0.0.1:12345\r\n", 0), Ok(12345));
        for s in [
            "https://127.0.0.1:8765",
            "http://localhost:8765",
            "http://127.0.0.1:80",
            "http://127.0.0.1:65536",
            "http://127.0.0.1:8765/index",
            "http://127.0.0.1:8765@other",
            "http://127.0.0.1:08765",
            " http://127.0.0.1:8765",
        ] {
            assert_eq!(handshake(s, 0), Err(Failure::Origin));
        }
        assert_eq!(
            handshake("http://127.0.0.1:23456", 12345),
            Err(Failure::Origin)
        );
    }
    #[test]
    fn persists_once_and_fails_closed() {
        let p = std::env::temp_dir().join(format!("studio-origin-test-{}", std::process::id()));
        fs::create_dir_all(&p).unwrap();
        assert_eq!(stored_port(&p), Ok(0));
        remember_port(&p, 12345).unwrap();
        assert_eq!(stored_port(&p), Ok(12345));
        remember_port(&p, 12345).unwrap();
        assert_eq!(remember_port(&p, 23456), Err(Failure::Config));
        fs::write(p.join("local-port"), "bad").unwrap();
        assert_eq!(stored_port(&p), Err(Failure::Config));
        fs::remove_dir_all(p).unwrap();
    }
    #[test]
    fn desktop_library_is_always_separate_from_legacy() {
        let home = std::env::temp_dir().join(format!("studio-profile-test-{}", std::process::id()));
        let legacy = home.join(".audiobook-studio");
        let existing = legacy.join("projects");
        fs::create_dir_all(&existing).unwrap();
        fs::write(existing.join("original.json"), b"preserve").unwrap();
        let app_data = home.join("appdata").join("org.spdore.audiobookstudio");
        let selected = data_root(app_data.clone());
        assert_eq!(selected, app_data.join("library"));
        assert!(!selected.starts_with(&legacy));
        fs::create_dir_all(selected).unwrap();
        assert_eq!(
            fs::read(existing.join("original.json")).unwrap(),
            b"preserve"
        );
        fs::remove_dir_all(home).unwrap();
    }
    #[cfg(unix)]
    #[test]
    fn silent_startup_can_time_out_and_reap_child() {
        use std::os::unix::fs::PermissionsExt;
        let p = std::env::temp_dir().join(format!("studio-timeout-test-{}", std::process::id()));
        fs::create_dir_all(&p).unwrap();
        let wrapper = p.join("silent-engine");
        fs::write(&wrapper, "#!/bin/sh\nexec sleep 120\n").unwrap();
        fs::set_permissions(&wrapper, fs::Permissions::from_mode(0o700)).unwrap();
        let (proc, rx) = Engine::start(&wrapper, &p, 0).unwrap();
        assert_eq!(
            rx.recv_timeout(Duration::from_millis(50)).unwrap_err(),
            mpsc::RecvTimeoutError::Timeout
        );
        let pid = proc.child.id();
        drop(proc);
        extern "C" {
            fn kill(pid: i32, sig: i32) -> i32;
        }
        assert_eq!(unsafe { kill(pid as i32, 0) }, -1);
        fs::remove_dir_all(p).unwrap();
    }
    #[cfg(unix)]
    #[test]
    fn starts_actual_python_studio_and_preserves_port_across_relaunch() {
        use std::net::TcpStream;
        use std::os::unix::fs::PermissionsExt;
        let p = std::env::temp_dir().join(format!("studio-process-test-{}", std::process::id()));
        fs::create_dir_all(&p).unwrap();
        let wrapper = p.join("studio-engine");
        // Run from the repo root (or use PYTHONPATH), no models or external calls.
        let repo = option_env!("CARGO_MANIFEST_DIR")
            .map(PathBuf::from)
            .and_then(|p| p.parent()?.parent().map(Path::to_owned))
            .unwrap_or_else(|| std::env::current_dir().unwrap());
        let py = format!("#!/usr/bin/env python3\nimport sys\nsys.path.insert(0, bytes.fromhex('{}').decode('utf-8'))\nfrom studio.server import main\nmain()\n",
            repo.to_string_lossy().as_bytes().iter().map(|b| format!("{b:02x}")).collect::<String>());
        fs::write(&wrapper, py).unwrap();
        fs::set_permissions(&wrapper, fs::Permissions::from_mode(0o700)).unwrap();
        let executable = std::env::var_os("STUDIO_TEST_ENGINE")
            .map(PathBuf::from)
            .unwrap_or(wrapper);
        let target = p.join("library");
        for _ in 0..2 {
            let requested = stored_port(&p).unwrap();
            let (mut engine, rx) = Engine::start(&executable, &target, requested).unwrap();
            let port = rx.recv_timeout(Duration::from_secs(15)).unwrap().unwrap();
            remember_port(&p, port).unwrap();
            let mut conn = TcpStream::connect(("127.0.0.1", port)).unwrap();
            conn.set_read_timeout(Some(Duration::from_secs(4))).unwrap();
            write!(
                conn,
                "GET /api/projects HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n"
            )
            .unwrap();
            let mut response = String::new();
            conn.read_to_string(&mut response).unwrap();
            assert!(response.contains("200 OK") && response.contains("projects"));
            assert!(engine.alive());
            drop(engine);
            assert!(TcpStream::connect(("127.0.0.1", port)).is_err());
        }
        fs::remove_dir_all(p).unwrap();
    }
}
