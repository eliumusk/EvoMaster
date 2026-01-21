# EvoMaster: 1.0 Development Version

<p align="center">
  【<a href="./README.md">English</a> | <a href="./README-zh.md">简体中文</a>】
</p>

EvoMaster is an agent system designed for iteratively completing scientific experiment tasks, focusing on scientific experiment scenarios such as MLE, Phys, Embody, etc.

## 🏗️ Project Architecture

- **agent**: Agent components (Session, Tools)
    
- **env**: Environment components (Cluster Scheduling, Docker Sandbox)
    
- **skills**: Skill components (Knowledge, Operator)
    

## 🛠️ Development Guidelines

Currently developing on **`dev/1.0`** branch.

### 1. Create Branch

```bash
git checkout dev/1.0
git pull origin dev/1.0
git checkout -b 1.0/your-name/feature-name
```

### 2. Commit Code

```bash
# Commit format: [{your-name}] {commit-message}
git commit -m "[your-name] Add MLE Agent implementation"
```

### 3. Sync and Submit Pull Request

Before submitting PR, make sure to sync the main branch and resolve conflicts:

```bash
git fetch origin dev/1.0
git merge origin/dev/1.0

# Commit after resolving conflicts (Merge Commit)
git commit -m "[your-name] Merge dev/1.0"

# Push to personal remote branch
git push origin 1.0/your-name/feature-name
```
Finally, create PR on Git platform, select `dev/1.0` as the target branch. PR title format: `[{your-name}] {feature description}`

## Quick start
### 1. Run one agent self-evolving with tool
```bash
cd EvoMaster
python run.py --agent minimal --config configs/agent/minimal/gpt-5-example.yaml --task "发现一个数学规律：给定一个序列：1, 4, 9, 16, 25, 36, 49, 64, 81, 100 请通过实验和分析找出这个序列的规律。你可以：1. 生成更多数据验证假设 2. 计算差值、比值等 3. 尝试找出通用公式 4. 验证你的发现 最后得出结论。"
```

### 2. Run multi-agent system with tool
```bash
cd EvoMaster
python run.py --agent minimal_multi_agent --config configs/agent/minimal_multi_agent/gpt-5-example.yaml --task "编写一个Python程序，实现以下功能： 1. 读取一个文本文件（如果不存在则创建示例文件） 2. 统计文件中每个单词的出现次数 3. 按照出现次数从高到低排序 4. 将结果保存到新文件 word_count.txt 中 5. 在终端输出前10个最常见的单词 请确保代码具有良好的错误处理和注释。"
```