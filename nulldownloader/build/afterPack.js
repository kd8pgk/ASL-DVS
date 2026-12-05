const path = require('node:path');
const { flipFuses, FuseV1Options, FuseVersion } = require('@electron/fuses');

const FUSES = {
  version: FuseVersion.V1,
  [FuseV1Options.RunAsNode]: false,
  [FuseV1Options.EnableCookieEncryption]: true,
  [FuseV1Options.EnableNodeOptionsEnvironmentVariable]: false,
  [FuseV1Options.EnableNodeCliInspectArguments]: false,
  [FuseV1Options.EnableEmbeddedAsarIntegrityValidation]: true,
  [FuseV1Options.OnlyLoadAppFromAsar]: true,
  [FuseV1Options.GrantFileProtocolExtraPrivileges]: true,
};

module.exports = async function afterPack(context) {
  if (context.electronPlatformName === 'win32') {
    await flipFuses(path.join(context.appOutDir, `${context.packager.appInfo.productFilename}.exe`), FUSES);
    return;
  }
  if (context.electronPlatformName !== 'linux') return;
  const bin = path.join(context.appOutDir, context.packager.executableName);
  await flipFuses(bin, FUSES);
};
