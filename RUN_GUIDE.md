# Run Guide

这个文件用于记录项目的本地运行、打包和 GitHub 更新流程。

## 1. 本地运行

```powershell
cd D:\AI_Project\Auto_click
.\.venv\Scripts\activate
python app\main.py
```

如果还没有虚拟环境：

```powershell
cd D:\AI_Project\Auto_click
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app\main.py
```

## 2. 打包成单文件 exe

```powershell
cd D:\AI_Project\Auto_click
.\.venv\Scripts\activate
python -m PyInstaller -F -n AutoClickFlow --noconsole --clean -y --add-data "app\assets;app\assets" --add-data "app\data;app\data" --collect-all PySide6 --collect-all cv2 --collect-all pyautogui app\main.py
```

输出文件：

```text
D:\AI_Project\Auto_click\dist\AutoClickFlow.exe
```

## 3. GitHub 提交更新

查看状态：

```powershell
git status
```

添加修改：

```powershell
git add .
```

提交：

```powershell
git commit -m "更新说明"
```

推送：

```powershell
git push
```

## 4. 首次克隆后恢复环境

```powershell
git clone https://github.com/ChenDR-s/autoclick-flow-tester.git
cd autoclick-flow-tester
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app\main.py
```

## 5. 建议维护规则

- 修改功能前先 `git pull`
- 一次改动对应一次明确的提交说明
- 打包前先确认 `python app\main.py` 能正常启动
- 不要把 `.venv`、`dist`、`build`、`reports` 提交到仓库
