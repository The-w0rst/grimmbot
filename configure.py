#!/usr/bin/env python3
"""Compatibility entry point for the masked, no-launch setup wizard."""
import sys

import install


def main():
    # Never use the legacy helper that echoed saved secrets inside prompts.
    sys.argv.insert(1, "--configure-only")
    return install.main()


if __name__ == "__main__":
    sys.exit(main())
