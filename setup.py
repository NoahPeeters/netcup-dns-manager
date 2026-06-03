#!/usr/bin/env python
# coding=utf-8

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="netcup-dns-manager",
    version="0.1.0",
    author="Noah Peeters",
    description="A command line tool to manage Netcup DNS records",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/noahpeeters/netcup-dns-manager",
    packages=find_packages(),
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.7",
    install_requires=[
        "requests>=2.28.0",
        "PyYAML>=6.0",
    ],
    entry_points={
        "console_scripts": [
            "netcup-dns-manager=src.main:main",
        ],
    },
)