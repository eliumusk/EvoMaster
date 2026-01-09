# EvoMaster: 1.0 开发版

EvoMaster 是一个用于迭代完成科学实验任务的 Agent 系统，主要针对 MLE、Phys、Embody 等科学实验场景。

## 项目架构

EvoMaster 采用三层架构设计：

- **agent**: 智能体组件（包含 Session、Tools）
- **env**: 环境组件（集群调度、Docker 沙箱）
- **skills**: 技能组件（Knowledge、Operator）

## 开发规范

### 当前版本

当前开发版本：**1.0**，所有开发基于 `dev/1.0` 分支。

### 分支管理

1. **创建个人分支**
   ```bash
   git checkout dev/1.0
   git pull origin dev/1.0
   git checkout -b 1.0/{your-name}/{feature-name}
   ```
   
   示例：
   ```bash
   git checkout -b 1.0/yuzhu/agent
   ```

2. **提交代码**
   - Commit 消息格式：`[{your-name}]: {commit内容}`
   - 示例：
     ```bash
     git commit -m "[yuzhu]: 添加 MLE Agent 实现"
     ```

3. **提交 PR 前准备**
   - 先 fetch 最新的 `dev/1.0` 分支
   - 在本地解决冲突并 merge
   ```bash
   git fetch origin dev/1.0
   git merge origin/dev/1.0
   # 解决冲突后
   git commit -m "[{your-name}]: merge dev/1.0"
   ```

4. **提交 Pull Request**
   - 推送个人分支到远程
   ```bash
   git push origin 1.0/{your-name}/{feature-name}
   ```
   - 在 Git 平台上创建 PR，目标分支选择 `dev/1.0`
   - PR 标题格式：`[{your-name}]: {功能描述}`

