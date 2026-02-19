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
from typing import List, Optional
from pydantic import BaseModel, Field, computed_field


class FileChanges(BaseModel):
    """File change statistics."""
    staged: int = 0
    unstaged: int = 0
    untracked_entries: int = 0
    untracked_files: int = 0
    
    @computed_field
    @property
    def has_changes(self) -> bool:
        """Check if there are any file changes."""
        return self.staged > 0 or self.unstaged > 0 or self.untracked_entries > 0


class BranchStatus(BaseModel):
    """Branch tracking status."""
    name: str
    ahead: int = 0
    behind: int = 0
    
    @computed_field
    @property
    def has_diverged(self) -> bool:
        """Check if branch has diverged from remote."""
        return self.ahead > 0 or self.behind > 0


class RepoStatus(BaseModel):
    """Git repository status."""
    path: str
    branch: BranchStatus
    changes: FileChanges
    
    @computed_field
    @property
    def has_changes(self) -> bool:
        """Check if repository has any changes."""
        return self.changes.has_changes or self.branch.has_diverged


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
                branch=BranchStatus(name=branch),
                changes=FileChanges()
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
        
        return RepoStatus(
            path=str(repo_path),
            branch=BranchStatus(name=branch, ahead=ahead, behind=behind),
            changes=FileChanges(
                staged=staged,
                unstaged=unstaged,
                untracked_entries=untracked,
                untracked_files=untracked_actual
            )
        )
    
    except (subprocess.TimeoutExpired, Exception) as e:
        return RepoStatus(
            path=str(repo_path),
            branch=BranchStatus(name='error'),
            changes=FileChanges()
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
        total_staged = sum(r.changes.staged for r in repos_with_changes)
        total_unstaged = sum(r.changes.unstaged for r in repos_with_changes)
        total_untracked = sum(r.changes.untracked_entries for r in repos_with_changes)
        total_untracked_actual = sum(r.changes.untracked_files for r in repos_with_changes)
        total_ahead = sum(r.branch.ahead for r in repos_with_changes)
        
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
    print(f"   Branch: {status.branch.name}")
    
    changes = []
    if status.changes.staged > 0:
        changes.append(f"{status.changes.staged} staged")
    if status.changes.unstaged > 0:
        changes.append(f"{status.changes.unstaged} unstaged")
    if status.changes.untracked_entries > 0:
        if status.changes.untracked_files > status.changes.untracked_entries:
            changes.append(f"{status.changes.untracked_entries} untracked ({status.changes.untracked_files} files)")
        else:
            changes.append(f"{status.changes.untracked_entries} untracked")
    if status.branch.ahead > 0:
        changes.append(f"{status.branch.ahead} commits ahead")
    if status.branch.behind > 0:
        changes.append(f"{status.branch.behind} commits behind")
    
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
