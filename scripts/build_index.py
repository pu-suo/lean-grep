"""CLI script to build a lean-grep search index from .lean source files."""

import argparse
import os
import sys

# Allow running directly from the repo root: python scripts/build_index.py
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from lean_grep.index import HybridIndex
from lean_grep.parser import parse_directory


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Build a hybrid BM25 + TF-IDF search index from .lean files.',
    )
    parser.add_argument('directory', help='Root directory to scan for .lean files')
    parser.add_argument(
        '--output', '-o',
        default='lean_grep_index',
        help='Output directory for the index (default: lean_grep_index)',
    )
    args = parser.parse_args()

    print(f'Parsing .lean files in: {args.directory}')
    print('Starting ripgrep/regex parsing...')
    declarations = parse_directory(args.directory)
    print(f'Parsing finished. Found {len(declarations)} declarations.')

    print('Starting embedding generation (BM25 + neural dense)...')
    index = HybridIndex(declarations)

    print(f'Saving index to: {args.output}')
    index.save(args.output)

    # Report total index size (walk subdirs).
    total_bytes = 0
    total_files = 0
    for dirpath, _, filenames in os.walk(args.output):
        for fn in filenames:
            total_bytes += os.path.getsize(os.path.join(dirpath, fn))
            total_files += 1
    print(f'Index size: {total_bytes / 1024:.1f} KB across {total_files} files')


if __name__ == '__main__':
    main()
