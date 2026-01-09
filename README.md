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
