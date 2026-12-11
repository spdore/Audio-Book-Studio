'use strict';
const zh = /^zh\b/i.test(navigator.language || '');
const messages = {
  active: ['正在启动本地引擎…','Starting the local audio engine…'],
  instance: ['工作台已经打开。请切换到现有窗口。','The studio is already open. Switch to its existing window.'],
  executable: ['找不到可运行的语音引擎。请重新安装，或检查自定义引擎路径。','The local engine could not be launched. Reinstall the desktop app or check the custom engine path.'],
  storage: ['无法打开本机应用数据。请检查文件权限及剩余空间。','Cannot open local application data. Check available storage and folder permissions.'],
  port: ['无法使用上次的本地端口。请关闭占用该端口的程序后重试。','The saved local port is unavailable. Close the program using that port and try again.'],
  config: ['本机端口配置无效。请先备份应用配置目录，再修复 local-port 文件。','Invalid local port configuration. Back up your app configuration folder before repairing local-port.'],
  timeout: ['本地引擎启动超时，进程已停止。','The local engine timed out and was stopped.'],
  engine: ['本地引擎停止或未能启动。已保存的项目仍在本机。','The local engine stopped or failed to start. Saved projects remain on this computer.'],
  origin: ['本地引擎返回了无效的启动地址。连接已取消。','The engine reported an invalid startup address. Connection was blocked.']
};
document.documentElement.lang = zh ? 'zh-CN' : 'en';
document.querySelector('h1').textContent = zh ? '有声工坊' : 'Audiobook Studio';
function render() {
  const key = location.hash.slice(1) || 'active';
  document.querySelector('#status').textContent=(messages[key] || messages.engine)[zh ? 0 : 1];
  document.querySelector('#detail').textContent=key==='active' ? '' : (zh ? '关闭此窗口后，可重新打开应用。' : 'Close this window and reopen the app to retry.');
}
window.addEventListener('hashchange',render); render();
