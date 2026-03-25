# AutoClick Flow Tester

本项目是一个 Windows 桌面自动化点击与截图的测试工具原型，提供流程图编辑、屏幕监控、自动执行与 HTML 报告。

## 功能概览
- 三块 UI：控制与节点、流程图、屏幕监控
- 节点类型：开始、结束、元素出现、元素消失、接口请求、接口返回、单击、双击、截图、等待、执行脚本、判断条件
- 运行后生成 HTML 报告与截图目录

## 安装
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

## 运行
```powershell
python app\main.py
```

## 使用方式
1. 选择节点类型并添加到流程图
2. 长按 Alt 依次点击多个节点可快速创建 Next 连线
3. True/False 连线仍使用“连接模式”选择连接类型
4. 右键节点可删除/复制/折叠，右键连线可改类型或删除
5. 按住空格拖拽画布，滚轮缩放视图，拖拽时按住 Shift 可临时关闭吸附
6. 快捷键：Ctrl+S 保存、Ctrl+O 加载、Ctrl+F 查找节点、Ctrl+C/Ctrl+V 复制粘贴、Ctrl+D 复制节点、F2/双击重命名、F5 运行、Shift+F5 停止
7. 点击界面上的 “?” 可打开使用教程
8. 模板图支持“截取”按钮，框选屏幕区域自动生成模板
9. 判断条件节点支持 C1/C2 表达式，使用 & | ! 和括号组合
10. 选中节点后在左侧设置模板图、阈值、超时、坐标、等待时间或脚本参数
11. 点击运行生成报告（保存在 `reports/时间戳/`）
