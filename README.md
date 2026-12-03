# 学习社群与协作互助系统

## 项目结构

```text
web/
├── manage.py
├── requirements.txt
├── learning_community/        # 项目配置、总路由、首页
├── accounts/                  # 登录注册、UserProfile、权限
├── study_groups/              # 学习小组和成员关系
├── questions/                 # 问题、状态和最佳答案
├── answers/                   # 回答、点赞和互评
├── dashboard/                 # 教师数据看板
├── common/                    # 跨 App 权限和公共逻辑
├── templates/                 # 页面模板
└── static/                    # CSS 和 JavaScript
```

各 Python 文件中的 `TODO` 注释标明了需要继续实现的内容。

## 快速运行

```bash
pip install -r requirements.txt
python manage.py makemigrations
python manage.py migrate
python manage.py runserver
```

## 小组分工

| 成员 | 负责内容 |
|---|---|
| 阿牛么惹落 | 整体架构、环境配置、学习小组管理 |
| 辛梦珂 | 问题发布与检索 |
| 冷雨佳 | 互助解答与点赞互评 |
| 安礼婷 | 登录注册、权限控制、最佳答案采纳与状态流转 |
| 李佳 | 教师数据看板、测试与演示材料 |

基于 Python + Django 的校园学习互助平台。学生可以在学习小组中发布知识点问题、互相解答并采纳最佳答案；教师可以查看未解决问题和班级高频困难知识点，辅助教学干预。

## 主要功能

- 学习小组创建与加入
- 知识点问题发布与检索
- 问题回答、点赞和互评
- 最佳答案采纳及问题状态流转
- 登录注册与权限控制
- 教师端问题数据看板

## 技术栈

- 后端：Python、Django
- 数据库：SQLite
- 前端：HTML、CSS、JavaScript、Django Template
