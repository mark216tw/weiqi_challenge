# 圍棋大挑戰

Windows 單機版圍棋遊戲，使用 Python `tkinter` 製作，支援雙人對戰與人機對戰。

## 功能

- 雙人對戰、人機對戰
- AI 難度：簡單 / 普通 / 困難
- 可調整悔棋次數
- 提子、自殺禁著、簡易打劫
- 即時計分與最後落子標示
- Windows 執行檔

## 專案結構

- `weiqi_challenge.py`：主程式
- `assets/game_icon.ico`：遊戲圖示
- `release/圍棋大挑戰.exe`：Windows 執行檔
- `run_weiqi_challenge.bat`：用 Python 啟動程式

## 執行方式

### 直接執行 Python 版本

```bat
python weiqi_challenge.py
```

### 執行 Windows 版本

直接開啟：

- `release/圍棋大挑戰.exe`

## 打包指令

```bat
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "圍棋大挑戰" --icon "assets\game_icon.ico" --add-data "assets\game_icon.ico;assets" "weiqi_challenge.py"
```

## 系統需求

- Windows
- Python 3.13+（若執行原始碼）
- `tkinter`（Python 內建）
