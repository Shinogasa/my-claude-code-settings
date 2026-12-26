#!/bin/sh
# tests/stub_command.py が作る偽コマンドの実体。symlink の名前で呼ばれ、隣の <名前>.stub を読み込む。
. "$0.stub"
