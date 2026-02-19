#!/usr/bin/env python3
"""
Git Status Checker - Scans folders for git repositories and reports uncommitted changes.

Usage:
    python git-status-checker.py [path]
    
    If no path is provided, scans the current directory.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple, Dict
from dataclasses import dataclass


@dataclass
class RepoStatus:
    """Represents the status of a git repository."""
    path: str
    has_changes: bool
    staged_files: int
    unstaged_files: int
    untracked_files: int
    untracked_actual_count: int  # Actual file count in untracked directories
    branch: str
    ahead: int
    behind: int


def is_git_repo(path: Path) -> bool:
    """Check if a directory is a git repository."""
    return (path / '.git').exists()


def count_files_in_path(path: Path) -> int:
    """Count total files in a path recursively."""
    try:
        count = 0
        for item in path.rglob('*'):
            if item.is_file():
                count += 1
        return count
    except (PermissionError, OSError):
        return 0


def get_repo_status(repo_path: Path) -> RepoStatus:
    """Get detailed status of a git repository."""
    try:
        # Get current branch
        branch_result = subprocess.run(
            ['git', '-C', str(repo_path), 'rev-parse', '--abbrev-ref', 'HEAD'],
            capture_output=True,
            text=True,
            timeout=5
        )
        branch = branch_result.stdout.strip() if branch_result.returncode == 0 else 'unknown'
        
        # Get status
        status_result = subprocess.run(
            ['git', '-C', str(repo_path), 'status', '--porcelain'],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if status_result.returncode != 0:
            return RepoStatus(
                path=str(repo_path),
                has_changes=False,
                staged_files=0,
                unstaged_files=0,
                untracked_files=0,
                branch=branch,
                ahead=0,
                behind=0
            )
        
        # Parse status output
        staged = 0
        unstaged = 0
        untracked = 0
        untracked_actual = 0
        untracked_paths = []
        
        for line in status_result.stdout.splitlines():
            if not line:
                continue
            
            status_code = line[:2]
            file_path = line[3:]  # Skip status code and space
            
            # Staged files (first character is not space or ?)
            if status_code[0] not in (' ', '?'):
                staged += 1
            
            # Unstaged files (second character is not space)
            if status_code[1] != ' ':
                unstaged += 1
            
            # Untracked files
            if status_code == '??':
                untracked += 1
                untracked_paths.append(file_path)
        
        # Count actual files in untracked directories
        for upath in untracked_paths:
            full_path = repo_path / upath
            if full_path.is_dir():
                untracked_actual += count_files_in_path(full_path)
            elif full_path.is_file():
                untracked_actual += 1
        
        # If no untracked paths found, use the entry count
        if untracked > 0 and untracked_actual == 0:
            untracked_actual = untracked
        
        # Get ahead/behind status
        ahead = 0
        behind = 0
        try:
            upstream_result = subprocess.run(
                ['git', '-C', str(repo_path), 'rev-list', '--left-right', '--count', f'{branch}...@{{u}}'],
                capture_output=True,
                text=True,
                timeout=5
            )
            if upstream_result.returncode == 0:
                parts = upstream_result.stdout.strip().split()
                if len(parts) == 2:
                    ahead = int(parts[0])
                    behind = int(parts[1])
        except (subprocess.TimeoutExpired, ValueError):
            pass
        
        has_changes = staged > 0 or unstaged > 0 or untracked > 0 or ahead > 0
        
        return RepoStatus(
            path=str(repo_path),
            has_changes=has_changes,
            staged_files=staged,
            unstaged_files=unstaged,
            untracked_files=untracked,
            untracked_actual_count=untracked_actual,
            branch=branch,
            ahead=ahead,
            behind=behind
        )
    
    except (subprocess.TimeoutExpired, Exception) as e:
        return RepoStatus(
            path=str(repo_path),
            has_changes=False,
            staged_files=0,
            unstaged_files=0,
            untracked_files=0,
            untracked_actual_count=0,
            branch='error',
            ahead=0,
            behind=0
        )


def find_git_repos(root_path: Path, max_depth: int = 3) -> List[Path]:
    """Find all git repositories in a directory tree."""
    repos = []
    
    def scan_directory(path: Path, current_depth: int):
        if current_depth > max_depth:
            return
        
        try:
            if is_git_repo(path):
                repos.append(path)
                return  # Don't scan inside git repos
            
            # Scan subdirectories
            for item in path.iterdir():
                if item.is_dir() and not item.name.startswith('.'):
                    scan_directory(item, current_depth + 1)
        except PermissionError:
            pass
    
    scan_directory(root_path, 0)
    return repos


def print_summary(repos_with_changes: List[RepoStatus], total_repos: int):
    """Print summary statistics."""
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total repositories found: {total_repos}")
    print(f"Repositories with changes: {len(repos_with_changes)}")
    print(f"Clean repositories: {total_repos - len(repos_with_changes)}")
    
    if repos_with_changes:
        total_staged = sum(r.staged_files for r in repos_with_changes)
        total_unstaged = sum(r.unstaged_files for r in repos_with_changes)
        total_untracked = sum(r.untracked_files for r in repos_with_changes)
        total_untracked_actual = sum(r.untracked_actual_count for r in repos_with_changes)
        total_ahead = sum(r.ahead for r in repos_with_changes)
        
        print(f"\nTotal files:")
        print(f"  - Staged: {total_staged}")
        print(f"  - Unstaged: {total_unstaged}")
        print(f"  - Untracked: {total_untracked} entries ({total_untracked_actual} actual files)")
        if total_ahead > 0:
            print(f"  - Commits ahead of remote: {total_ahead}")


def print_repo_details(status: RepoStatus):
    """Print detailed information about a repository."""
    repo_name = Path(status.path).name
    print(f"\n📁 {repo_name}")
    print(f"   Path: {status.path}")
    print(f"   Branch: {status.branch}")
    
    changes = []
    if status.staged_files > 0:
        changes.append(f"{status.staged_files} staged")
    if status.unstaged_files > 0:
        changes.append(f"{status.unstaged_files} unstaged")
    if status.untracked_files > 0:
        if status.untracked_actual_count > status.untracked_files:
            changes.append(f"{status.untracked_files} untracked ({status.untracked_actual_count} files)")
        else:
            changes.append(f"{status.untracked_files} untracked")
    if status.ahead > 0:
        changes.append(f"{status.ahead} commits ahead")
    if status.behind > 0:
        changes.append(f"{status.behind} commits behind")
    
    if changes:
        print(f"   Changes: {', '.join(changes)}")


def main():
    """Main entry point."""
    # Determine scan path
    if len(sys.argv) > 1:
        scan_path = Path(sys.argv[1]).resolve()
    else:
        scan_path = Path.cwd()
    
    if not scan_path.exists():
        print(f"Error: Path '{scan_path}' does not exist.", file=sys.stderr)
        sys.exit(1)
    
    if not scan_path.is_dir():
        print(f"Error: Path '{scan_path}' is not a directory.", file=sys.stderr)
        sys.exit(1)
    
    print(f"Scanning for git repositories in: {scan_path}")
    print("This may take a moment...\n")
    
    # Find all repos
    repos = find_git_repos(scan_path)
    
    if not repos:
        print("No git repositories found.")
        sys.exit(0)
    
    print(f"Found {len(repos)} git repositories. Checking status...\n")
    
    # Check status of each repo
    repos_with_changes = []
    clean_repos = []
    
    for repo in sorted(repos):
        status = get_repo_status(repo)
        if status.has_changes:
            repos_with_changes.append(status)
        else:
            clean_repos.append(status)
    
    # Print results
    print("=" * 80)
    print("REPOSITORIES WITH UNCOMMITTED CHANGES")
    print("=" * 80)
    
    if repos_with_changes:
        for status in repos_with_changes:
            print_repo_details(status)
    else:
        print("\n✓ All repositories are clean!")
    
    # Print summary
    print_summary(repos_with_changes, len(repos))
    
    # Optionally list clean repos
    if clean_repos and repos_with_changes:
        print(f"\n✓ Clean repositories ({len(clean_repos)}):")
        for status in clean_repos:
            print(f"  - {Path(status.path).name}")


if __name__ == '__main__':
    main()
