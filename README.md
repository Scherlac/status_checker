# Git Status Checker

A Python tool that scans directories for git repositories and reports uncommitted changes with detailed statistics.

## Features

- 🔍 Recursively scans directories for git repositories
- 📊 Shows detailed statistics for each repository with changes
- 📁 Counts actual files in untracked directories (not just entries)
- 🌿 Displays branch tracking status (ahead/behind remote)
- 📈 Provides summary statistics across all repositories
- ✅ Lists clean repositories

## Installation

1. Clone or download this repository
2. Create a virtual environment and install dependencies:

```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

### Basic Usage

Scan the current directory:
```bash
python git-status-checker.py
```

Scan a specific directory:
```bash
python git-status-checker.py /path/to/scan
```

### Example Output

```
📁 my-project
   Path: /workspace/my-project
   Branch: main
   Changes: 5 staged, 3 unstaged, 2 untracked (842 files), 1 commits ahead

================================================================================
SUMMARY
================================================================================
Total repositories found: 56
Repositories with changes: 34
Clean repositories: 22

Total files:
  - Staged: 90
  - Unstaged: 545
  - Untracked: 397 entries (7519 actual files)
  - Commits ahead of remote: 3
```

## Architecture

The tool follows clean code principles (SOLID, DRY, KISS, YAGNI):

### Data Models (Pydantic)

- **`FileChanges`**: File change statistics with computed properties
- **`BranchStatus`**: Branch tracking information
- **`RepoStatus`**: Composes FileChanges and BranchStatus

### Key Functions

- `find_git_repos()`: Recursively finds git repositories (configurable max depth)
- `get_repo_status()`: Extracts detailed status for a single repository
- `count_files_in_path()`: Recursively counts actual files in untracked directories

## Requirements

- Python 3.10+
- pydantic >= 2.0.0

## License

MIT
