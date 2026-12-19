# crawler-danbooru

独立的 **Danbooru (`danbooru.donmai.us`)** 图源抓取器，默认**无需任何账号**即可运行：

- **无页数限制游标翻页**：使用 Danbooru 官方 `page=a{id}`（向后追新）与 `page=b{id}`（向前历史回补）键集游标，不受匿名用户 1000 页页码上限限制，也不占用匿名标签槽位。
- **高保真未裁剪预览图选型**：优先从 `media_asset.variants` / `large_file_url` 中选取**未裁剪且短边 ≥ 480px** 的 Sample 图（约 850px 宽，~150KB）；对于超长条漫或超宽全景图自动回退 `file_url`，保证 `small_288` 向量特征与原图高度一致。
- **双出处提取**：自动记录 `https://danbooru.donmai.us/posts/{id}` 以及清洗规范化后的画师原始链接（如把 `i.pximg.net` 直链自动转为 `https://www.pixiv.net/artworks/{id}`、把旧推文链接转为 `https://x.com/...`）。
- **可选单账号提速**：若设置了环境变量 `DANBOORU_USERNAME` 与 `DANBOORU_API_KEY`，会自动附带认证信息以获得更高配额。

## 常用命令

```bash
# 1. 检查本地 truehero 后端与 Danbooru 网络连通性（支持 --proxy 或 HTTPS_PROXY）
python -m crawler_danbooru check-network

# 2. 干跑测试 1 页列表解析（不下载图片、不写状态）
python -m crawler_danbooru run --dry-run --max-pages 1

# 3. 定量抓取 32 张图片入库（默认 storage_mode=thumbnail_only）
python -m crawler_danbooru run --direction backward --max-images 32

# 4. 常驻增量 + 历史回补守护模式
python -m crawler_danbooru run --direction both --max-pages 2 --daemon --interval 180
```
