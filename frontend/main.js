const { app, BrowserWindow, session, dialog } = require('electron');
const { spawn } = require('child_process');
const path = require('path');
const http = require('http');
const fs = require('fs');
const crypto = require('crypto');

app.setPath('userData', path.join(app.getPath('appData'), 'NeuroEYE-Desktop'));

const SERVER_URL = 'http://127.0.0.1:3000';
const MAX_LOG_CHARS = 20000;

let nextServer;
let serverLogs = '';

function appendServerLog(chunk) {
  serverLogs = (serverLogs + chunk).slice(-MAX_LOG_CHARS);
}

// Cada instalação gera e persiste o seu próprio segredo, em vez de embutir
// um valor fixo no binário/git (o mesmo para toda instalação).
function getOrCreateAuthSecret() {
  const secretPath = path.join(app.getPath('userData'), 'auth-secret.txt');
  try {
    return fs.readFileSync(secretPath, 'utf8').trim();
  } catch {
    const secret = crypto.randomBytes(32).toString('base64');
    fs.mkdirSync(path.dirname(secretPath), { recursive: true });
    fs.writeFileSync(secretPath, secret, { mode: 0o600 });
    return secret;
  }
}

// No Windows, spawn com shell:true faz nextServer apontar para o cmd.exe,
// não para o processo real do npm/Next — kill() nele não derruba a árvore
// inteira. taskkill /T mata o processo e todos os filhos.
function killServer() {
  if (!nextServer) return;
  if (process.platform === 'win32') {
    spawn('taskkill', ['/pid', String(nextServer.pid), '/T', '/F']);
  } else {
    nextServer.kill();
  }
  nextServer = null;
}

function waitForServer(url, retries, callback) {
  http.get(url, (res) => {
    res.resume();
    if (res.statusCode >= 200 && res.statusCode < 300) {
      callback();
      return;
    }
    retryOrFail(url, retries, callback);
  }).on('error', () => retryOrFail(url, retries, callback));
}

function retryOrFail(url, retries, callback) {
  if (retries <= 0) {
    killServer();
    dialog.showErrorBox('Erro ao iniciar servidor NeuroEYE', serverLogs || 'Tempo esgotado na porta 3000.');
    app.quit();
    return;
  }
  setTimeout(() => waitForServer(url, retries - 1, callback), 500);
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true
    }
  });

  win.loadURL(SERVER_URL);
}

app.whenReady().then(() => {
  session.defaultSession.setDevicePermissionHandler((details) => {
    if (details.origin !== SERVER_URL) return false;
    return details.deviceType === 'serial' || details.deviceType === 'usb';
  });

  if (!app.isPackaged) {
    const cmd = process.platform === 'win32' ? 'npm.cmd' : 'npm';
    nextServer = spawn(cmd, ['run', 'dev'], { cwd: __dirname, shell: true });
  } else {
    const standaloneDir = path.join(process.resourcesPath, 'standalone');
    const serverScript = path.join(standaloneDir, 'server.js');
    nextServer = spawn(process.execPath, [serverScript], {
      cwd: standaloneDir,
      env: {
        ...process.env,
        ELECTRON_RUN_AS_NODE: '1',
        PORT: '3000',
        HOSTNAME: '127.0.0.1',
        AUTH_SECRET: getOrCreateAuthSecret(),
        DATABASE_URL: 'postgresql://neuroeye:neuroeye@127.0.0.1:5433/neuroeye?schema=public'
      }
    });
  }

  nextServer.stdout.on('data', (data) => appendServerLog(data.toString()));
  nextServer.stderr.on('data', (data) => appendServerLog(data.toString()));
  nextServer.on('error', (err) => appendServerLog('\nSpawn error: ' + err.message));

  waitForServer(SERVER_URL, 60, createWindow);
});

app.on('window-all-closed', () => {
  killServer();
  if (process.platform !== 'darwin') app.quit();
});
