# Heat Shrink Intelligence V3：12个月历史回填版

## 功能
- Weekly Report：最新一份报告。
- Archive：其余历史周报，支持关键词、日期搜索。
- **Backfill 12 months of news**：一次性手动尝试回填过去365天的历史新闻，按自然周生成 Markdown。
- **Weekly research and publish**：每周一北京时间09:00自动采集上一自然周的新闻。
- 不需要任何 AI API Key。

## 上传到 GitHub（请保留文件夹路径）
将压缩包解压后的内容放在仓库根目录，不要只上传 ZIP。旧版同名文件需覆盖。
必须包含：
- `.github/workflows/history.yml`
- `.github/workflows/weekly.yml`
- `.github/workflows/deploy.yml`
- `scripts/collect.py`
- `scripts/build.py`
- `assets/index.html`, `assets/style.css`, `assets/app.js`
- `sources.json`, `requirements.txt`, `reports/.gitkeep`

## 启动历史采集
1. GitHub → Settings → Pages → Source 选择 **GitHub Actions**。
2. GitHub → Settings → Actions → General → Workflow permissions 选择 **Read and write permissions**。
3. GitHub → Actions → **Backfill 12 months of news** → **Run workflow** → main。
4. 运行完成后，进入 Code → `reports/` 检查生成的 `YYYY-MM-DD.md` 文件。
5. 刷新 Pages，最新一期显示在 Weekly Report，之前的在 Archive。
6. 以后 **Weekly research and publish** 每周一自动更新，也可手动运行。

## 重要限制
- 过去12个月是**尝试回填的检索时间范围**，不是保证收集52期。Google News RSS 可能不提供完整历史新闻，查询可能被限流。
- 聚合源的发布日期不等于原始来源的核实日期；原始链接可能跳转。请人工核查后用于研发。
- 没有可信日期的条目不会入库；没有条目的周不生成虚构报告。
- 这是**新闻索引基础版**，不包含 AI 专业分析，后续可用公司批准的 Azure AI 服务升级。
- GitHub Pages 是公开网页，不要上传公司机密。
- 如果你的默认分支不是 `main`，请调整 workflow 中的 `ref` 和 `branches`。
