#!/usr/bin/env python3
"""Compatibility entry point for existing photo-clue-video plans."""
import sys
sys.dont_write_bytecode = True
from photo_clue import main

if __name__=='__main__':
    args = sys.argv[1:]
    task = 'video'
    if '--preview' in args:
        args.remove('--preview')
        task = 'preview'
        args += ['--profile','vertical']
    raise SystemExit(main([task]+args))
