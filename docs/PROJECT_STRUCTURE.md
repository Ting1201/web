# 项目文件与实现说明

本文件说明各目录和文件需要实现的内容，与代码中的 TODO 注释保持一致。

## 项目层

- `manage.py`：Django 命令行入口。
- `learning_community/settings.py`：App、数据库、模板、静态文件、登录跳转配置。
- `learning_community/urls.py`：挂载账号、小组、问题、回答和教师看板路由。
- `learning_community/views.py`：首页统计与导航数据。

## 账号模块 accounts

- `models.py`：UserProfile，保存显示名称和 student/teacher 身份。
- `forms.py`：注册表单和字段校验。
- `views.py`：注册、登录、退出。
- `signals.py`：创建用户时自动创建 UserProfile。
- `urls.py`：账号路由。
- `admin.py`：在后台设置教师身份。

## 小组模块 study_groups

- `models.py`：StudyGroup、GroupMember。
- `forms.py`：小组创建和编辑。
- `views.py`：列表、详情、创建、加入。
- `urls.py`：小组路由。

## 问题模块 questions

- `models.py`：Question 及 pending/resolved 状态。
- `forms.py`：问题发布、编辑、搜索筛选。
- `views.py`：列表、详情、增删改、关键字搜索、采纳最佳答案。
- `urls.py`：问题与采纳路由。

## 回答模块 answers

- `models.py`：Answer、AnswerLike、最佳答案标记。
- `forms.py`：回答提交和长度校验。
- `views.py`：回答增删改、点赞/取消点赞。
- `urls.py`：回答路由。

## 教师看板 dashboard

- `views.py`：未解决问题数量和回答数 Top 5。
- `urls.py`：教师看板路由。

## 公共模块 common

- `permissions.py`：教师身份、组员身份、问题查看和采纳权限判断。

## 模板与静态资源

- `templates/base.html`：全站布局、消息提示和静态资源入口。
- `templates/partials/`：导航栏和消息组件。
- `templates/accounts/`：登录和注册页。
- `templates/study_groups/`：小组列表、详情和表单。
- `templates/questions/`：问题列表、详情、表单和删除确认。
- `templates/answers/`：回答表单和删除确认。
- `templates/dashboard/`：教师数据看板。
- `static/css/style.css`：全站样式。
- `static/js/main.js`：公共前端交互。
