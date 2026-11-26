const config = require('../config/index');

// 把启动参数解析成 H5 路径。
// target 支持 home、login、share；share 需要同时带 token。
function resolvePath(query) {
  const q = query || {};
  const target = q.target || config.DEFAULT_TARGET;

  if (target === 'share') {
    const token = q.token ? encodeURIComponent(q.token) : '';
    if (!token) {
      return config.ROUTES.home;
    }
    return config.ROUTES.share.replace('{token}', token);
  }

  return config.ROUTES[target] || config.ROUTES.home;
}

// 拼出最终地址；from=miniprogram 让 H5 知道当前在小程序容器里。
function buildUrl(query) {
  const q = query || {};
  const base = (config.USE_DEV_BASE ? config.DEV_BASE_URL : config.H5_BASE_URL).replace(/\/+$/, '');
  const path = resolvePath(q);
  const params = ['from=miniprogram'];

  if (q.next) {
    params.push('next=' + encodeURIComponent(q.next));
  }

  const joiner = path.indexOf('?') >= 0 ? '&' : '?';
  return base + path + joiner + params.join('&');
}

module.exports = {
  resolvePath,
  buildUrl
};
