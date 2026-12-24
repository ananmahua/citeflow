# 学习导航页

直接用浏览器打开 `index.html` 即可，不需要联网加载样式或脚本。也可以从项目根目录启动本地静态服务：

```powershell
python -m http.server 8090 --directory learning-hub
```

然后打开 `http://127.0.0.1:8090/`。

## 功能

- 四个学习阶段，19 张资源卡片与 21 个外部链接；
- Python、CS50P、HTTP/FastAPI、Git、检索与 RAG、LangGraph、MySQL、Redis、Docker、React 等资料；
- 每张卡片可标记“已读”，浏览器本地保存学习进度；
- 外部链接全部在新标签页打开；
- 桌面与手机宽度均可用，不依赖第三方字体、脚本或统计服务。

已读状态保存在当前浏览器的 `localStorage` 中，不会上传到 GitHub。
