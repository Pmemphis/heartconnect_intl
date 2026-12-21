import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.heartconnect.global',
  appName: 'HeartConnect Global',
  webDir: 'www',
  server: {
    url: 'https://heartconnect-global.bg5.net',
    cleartext: false,
    allowNavigation: ['heartconnect-global.bg5.net'],
    errorPath: 'offline.html',
  },
  android: {
    allowMixedContent: false,
    captureInput: true,
    webContentsDebuggingEnabled: false,
  },
};

export default config;
