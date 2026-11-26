const config = require('../../config/index');
const urlHelper = require('../../utils/url');

Page({
  data: {
    url: '',
    showWeb: false,
    failed: false,
    tip: '正在进入'
  },

  onLoad(query) {
    this.query = query || {};
    wx.setNavigationBarTitle({ title: config.APP_NAME });
    this.openH5();
  },

  openH5() {
    const url = urlHelper.buildUrl(this.query);
    this.setData({
      url,
      showWeb: true,
      failed: false,
      tip: '正在进入'
    });
  },

  onWebLoad() {
    if (this.data.failed) {
      this.setData({ failed: false });
    }
  },

  onWebError(event) {
    console.error('H5 加载失败', event && event.detail);
    this.setData({
      showWeb: false,
      failed: true,
      tip: '页面加载失败，请检查网络或域名配置'
    });
  },

  // H5 内通过微信 JSSDK 的 wx.miniProgram.postMessage 回传消息
  onMessage(event) {
    const list = (event && event.detail && event.detail.data) || [];
    const last = list[list.length - 1];
    if (last && last.title) {
      wx.setNavigationBarTitle({ title: last.title });
    }
  },

  retry() {
    this.setData({ showWeb: false });
    setTimeout(() => this.openH5(), 60);
  },

  onShareAppMessage() {
    return {
      title: config.APP_NAME,
      path: '/pages/index/index?target=home'
    };
  },

  onShareTimeline() {
    return { title: config.APP_NAME };
  }
});
