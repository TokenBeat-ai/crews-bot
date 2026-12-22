// Electron's packaging tools still import the default export used by plist 3.
import * as plist from 'plist-modern';
export * from 'plist-modern';
export default plist;
