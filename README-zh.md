# EvoMaster: 1.0 开发版

<p align="center">
  【<a href="./README.md">English</a> | <a href="./README-zh.md">简体中文</a>】
</p>

EvoMaster 是一个用于迭代完成科学实验任务的 Agent 系统，专注于 MLE、Phys、Embody 等科学实验场景。

## 🏗️ 项目架构

- **agent**: 智能体组件（Session, Tools）
    
- **env**: 环境组件（Cluster Scheduling, Docker Sandbox）
    
- **skills**: 技能组件（Knowledge, Operator）
    

## 🛠️ 开发规范

当前基于 **`dev/1.0`** 分支开发。

### 1. 创建分支

```bash
git checkout dev/1.0
git pull origin dev/1.0
git checkout -b 1.0/your-name/feature-name
```

### 2. 提交代码

```bash
# 提交格式: [{your-name}] {commit-message}
git commit -m "[your-name] Add MLE Agent implementation"
```

### 3. 同步与提交Pull Request

提交 PR 前，务必先同步主分支并解决冲突：

```bash
git fetch origin dev/1.0
git merge origin/dev/1.0

# 解决冲突后提交 (Merge Commit)
git commit -m "[your-name] Merge dev/1.0"

# 推送到个人远程分支
git push origin 1.0/your-name/feature-name
```
最后在 Git 平台上创建 PR，选择 `dev/1.0` 作为目标分支。PR 标题格式：`[{your-name}] {功能描述}`

