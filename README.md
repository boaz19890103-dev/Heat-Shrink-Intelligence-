# 热缩管行业研发情报周报（GitHub Pages 部署包）

每周一北京时间约 09:23 自动采集热缩管相关公开信息，按 7 大研发类别生成周报。网站包含两个页面：
- **Weekly Report**：最新一期周报
- **Archive**：全部往期周报

## 文件结构
```
.github/workflows/weekly-report.yml   自动运行与发布流程
scripts/generate_report.py            采集信息并生成周报
scripts/build_site.py                 生成网站页面
config/sources.json                   搜索关键词、分类、星级规则（可自行修改）
prompts/weekly_report_prompt.md       AI 周报提示词（接入 Azure AI 后使用）
reports/                              每期周报（Markdown）
data/reports.json                     周报目录；data/last_run.json 为最近一次运行日志
assets/style.css                      网站样式
```

## 部署步骤
1. **新建仓库**：GitHub 右上角 **+** → **New repository**，填写名称，选 **Public**，点 **Create repository**。
2. **上传文件**：解压压缩包，在仓库页面点 **uploading an existing file**（或 **Add file → Upload files**），把解压后文件夹**里面的全部内容**（包括 `.github` 文件夹）拖进去，点 **Commit changes**。
   - Mac 默认隐藏 `.github`，在 Finder 中按 `Cmd + Shift + .` 可显示。
   - 上传后确认仓库中有 `.github/workflows/weekly-report.yml`。如果没有，点 **Add file → Create new file**，文件名输入 `.github/workflows/weekly-report.yml`，再粘贴该文件内容并提交。
3. **开启 Pages**：**Settings → Pages → Build and deployment → Source** 选 **GitHub Actions**。
4. **开启写入权限**：**Settings → Actions → General → Workflow permissions** 选 **Read and write permissions**，点 **Save**。
5. **生成第一期**：**Actions** → 左侧 **Weekly HST R&D Report** → **Run workflow** → **Run workflow**。等待约 3–5 分钟出现绿色对勾。
6. **访问网站**：**Settings → Pages** 顶部会显示网址，一般是 `https://<用户名>.github.io/<仓库名>/`。

## 两种生成模式
| 模式 | 条件 | 内容 |
|---|---|---|
| 规则模式（默认） | 无需任何 API | 免费采集公开新闻 RSS，按 7 大类归类、关键词定星级，并附各类别的研发关注提示。**没有 AI 分析。** |
| AI 分析模式 | 配置 Azure OpenAI Secrets | 把采集结果和 `prompts/weekly_report_prompt.md` 发送给模型，生成含研发启示、趋势研判的周报；调用失败时会自动回退到规则模式 |

**启用 AI 模式**（拿到公司批准的 Azure OpenAI 资源后）：**Settings → Secrets and variables → Actions → New repository secret**，依次添加：
- `AZURE_OPENAI_ENDPOINT`：例如 `https://xxx.openai.azure.com`
- `AZURE_OPENAI_API_KEY`
- `AZURE_OPENAI_DEPLOYMENT`：模型部署名称
- `AZURE_OPENAI_API_VERSION`：选填，默认 `2024-06-01`

## 自定义
- **改关键词或分类**：编辑 `config/sources.json` 的 `queries`；`require_core: true` 表示结果必须包含“热缩/heat shrink”等核心词。
- **排除噪音**：在 `exclude_terms` 中加词（已默认排除股价类新闻和包装收缩膜）。
- **加 RSS 源**：在 `extra_rss` 中添加，例如 `{"name": "某来源", "url": "https://.../rss", "category": "materials", "require_core": true}`。
- **改运行时间**：修改 workflow 中的 `cron`（使用 UTC 时间；GitHub 定时任务可能延迟几分钟到几十分钟）。
- **手动修改某期周报**：直接编辑 `reports/日期.md` 并提交，网站会自动重新发布。

## 常见问题
- **Actions 运行失败**：点开失败的运行记录查看具体步骤。如果失败在 “Collect and generate”，通常是信息源暂时无法访问，可以稍后重新运行；详情见 `data/last_run.json`。
- **网站显示“暂无周报”**：按第 5 步手动运行一次。
- **部署步骤报错**：检查第 3、4 步的设置；如果仓库默认分支不是 `main`，请修改 workflow 中的 `branches`。
- **定时任务停止运行**：公开仓库如果 60 天没有任何活动，GitHub 会自动停用定时任务。在 Actions 页面点 **Enable workflow** 即可恢复。
- **提交步骤报错**：如果 main 分支开启了分支保护（不允许直接推送），需要关闭保护或允许 GitHub Actions 推送。
