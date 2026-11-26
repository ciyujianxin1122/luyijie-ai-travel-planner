// 小程序端唯一的配置入口。
// 1. 正式运行时，H5_BASE_URL 必须是已备案的 https 域名，并在小程序后台
//    “开发管理 / 开发设置 / 业务域名”里加入该域名，否则 web-view 会白屏。
// 2. 本地联调时把 USE_DEV_BASE 设为 true，使用 DEV_BASE_URL，
//    并在微信开发者工具“详情 / 本地设置”里勾选“不校验合法域名”。
//    注意：真机调试时 127.0.0.1 指的是手机自己，必须换成电脑的局域网 IPv4，
//    手机与电脑连同一个 Wi-Fi，且电脑防火墙放行 5000 端口；换网络后 IP 会变，
//    用 ipconfig 查新的 WLAN IPv4 再改这一行。
// 3. ROUTES 与 Flask 路由一一对应，改后端路径时只改这里。
const H5_BASE_URL = 'https://density-belief-return-proceedings.trycloudflare.com';
const DEV_BASE_URL = 'http://172.34.66.176:5000';
const USE_DEV_BASE = false;

const APP_NAME = '旅迹AI旅行规划师';
const DEFAULT_TARGET = 'home';

const ROUTES = {
  home: '/',
  login: '/login',
  share: '/s/{token}'
};

module.exports = {
  H5_BASE_URL,
  DEV_BASE_URL,
  USE_DEV_BASE,
  APP_NAME,
  DEFAULT_TARGET,
  ROUTES
};
