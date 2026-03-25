# AutoClick Flow Tester

`AutoClick Flow Tester` 是一个面向 Windows 桌面程序的可视化自动化测试工具。  
它提供流程图式操作编排、模板图像匹配点击、截图、脚本执行、条件判断和 HTML 报告输出，目标是让非开发人员也能通过拖拽和配置完成自动化流程。

## 主要功能

- 流程图编辑工作台
- 节点池拖拽建图
- `Next / True / False` 三种连线
- `Alt` 快速连续创建 `Next` 连线
- 模板匹配点击和坐标点击
- 全屏或区域截图
- 外部脚本/命令执行
- 多条件判断与表达式组合
- 运行进度高亮
- HTML 测试报告输出
- 单文件 `exe` 打包分发

## 节点类型

- `开始`：流程入口
- `结束`：流程终点
- `元素出现`：等待模板出现
- `元素消失`：等待模板消失
- `接口请求`：预留节点
- `接口返回`：预留节点
- `单击`：模板匹配或坐标点击
- `双击`：模板匹配或坐标双击
- `截图`：全屏或区域截图
- `等待`：固定时长等待
- `执行脚本`：运行外部命令并判定结果
- `判断条件`：支持多条件组合与 `& | !` 表达式

## 环境要求

- Windows 10/11
- Python 3.14
- 多屏环境可用

## 安装依赖

```powershell
cd D:\AI_Project\Auto_click
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

## 源码运行

```powershell
cd D:\AI_Project\Auto_click
.\.venv\Scripts\activate
python app\main.py
```

## exe 运行

单文件版本：

```text
dist\AutoClickFlow.exe
```

目录版本：

```text
dist\AutoClickFlow\AutoClickFlow.exe
```

## 快速使用

1. 从节点池拖拽节点到画布。
2. 使用 `Alt + 鼠标左键` 依次点击节点，快速创建 `Next` 连线。
3. 使用线池创建 `True / False` 连线。
4. 选中节点后，在右侧 `节点属性` 面板中配置参数。
5. 点击运行，查看日志、监控画面和高亮执行进度。
6. 运行结束后在 `reports/` 下查看 HTML 报告。

## 常用快捷键

- `Ctrl + S`：保存流程
- `Ctrl + O`：加载流程
- `Ctrl + F`：查找节点
- `Ctrl + C / Ctrl + V`：复制 / 粘贴节点
- `Ctrl + D`：复制当前节点
- `F5`：运行
- `Shift + F5`：停止
- `Esc`：取消当前连线状态
- `空格拖动`：平移画布
- `滚轮`：缩放画布

## 报告输出

运行完成后会生成 HTML 报告，包含：

- 执行日志
- 步骤列表
- 截图
- 执行耗时
- 错误信息
- 失败节点定位

默认输出目录：

```text
reports\
```

## 打包

单文件打包命令：

```powershell
cd D:\AI_Project\Auto_click
.\.venv\Scripts\activate
python -m PyInstaller -F -n AutoClickFlow --noconsole --clean -y --add-data "app\assets;app\assets" --add-data "app\data;app\data" --collect-all PySide6 --collect-all cv2 --collect-all pyautogui app\main.py
```

生成文件：

```text
dist\AutoClickFlow.exe
```

## 仓库说明

建议提交到 GitHub 的内容：

- 源代码
- `README.md`
- `requirements.txt`
- `.gitignore`

建议不要提交的内容：

- `.venv/`
- `dist/`
- `build/`
- 本地模板截图
- 本地报告文件

## 当前状态

这是一个可运行的原型工具，已经覆盖流程图编辑、点击、截图、脚本执行、判断条件和报告输出等核心链路。  
后续可以继续扩展接口节点、断言体系、流程复用和更完整的测试用例管理。
