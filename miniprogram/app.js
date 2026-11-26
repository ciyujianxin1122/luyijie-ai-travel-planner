const config = require('./config/index');

App({
  globalData: {
    appName: config.APP_NAME,
    launchQuery: {}
  },

  onLaunch(options) {
    // 记录启动参数，供页面在 onLoad 之前读取
    this.globalData.launchQuery = (options && options.query) || {};
  }
});
