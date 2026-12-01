SHELL := /bin/bash
.DEFAULT_GOAL := dist
PKG_NAME := xlean-omega
DIST_DIR := dist
ARCHIVE := $(DIST_DIR)/$(PKG_NAME).tar.gz

.PHONY: dist clean

dist:
	mkdir -p $(DIST_DIR)
	tar -czf $(ARCHIVE) \
		--exclude='.git' \
		--exclude='dist' \
		--exclude='__pycache__' \
		--exclude='*.pyc' \
		install.sh Makefile pyproject.toml lib src tests docs

clean:
	rm -rf $(DIST_DIR)
