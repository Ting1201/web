// 公共交互脚本。
// TODO: 统一处理表单提交防重复、消息自动隐藏、确认删除等交互。
document.addEventListener('DOMContentLoaded', () => {
    // 当前保持为零依赖的普通页面，后续按需补充交互。
});

// 教师看板筛选体验：整页刷新后恢复到提交筛选前的滚动位置（方案 A）。
// 说明：base.html 已全局引入本文件；这里通过页面标记判断是否在教师看板，
// 非教师看板页面不启用任何逻辑，也不改变浏览器默认滚动行为。
(function () {
    'use strict';

    // 独立命名空间键，避免与其他页面或脚本冲突。
    var SCROLL_KEY = 'teacherDashboard:scrollY';
    var PENDING_KEY = 'teacherDashboard:restorePending';
    // 有限次重试，避免无限循环；布局稳定后通常一两次即可到位。
    var MAX_RESTORE_FRAMES = 8;

    // sessionStorage 在隐私模式或受限安全策略下可能抛错，统一静默降级。
    function safeGet(key) {
        try {
            return window.sessionStorage.getItem(key);
        } catch (error) {
            return null;
        }
    }

    function safeSet(key, value) {
        try {
            window.sessionStorage.setItem(key, value);
        } catch (error) {
            // 存储不可用时退化为浏览器默认行为，不影响页面其他功能。
        }
    }

    function safeRemove(key) {
        try {
            window.sessionStorage.removeItem(key);
        } catch (error) {
            // 忽略清理失败，避免中断脚本。
        }
    }

    function clearRestoreState() {
        safeRemove(SCROLL_KEY);
        safeRemove(PENDING_KEY);
    }

    // 读取并校验滚动值：拒绝空值、NaN、无穷和负数。
    function readScrollY() {
        var raw = safeGet(SCROLL_KEY);
        if (raw === null || raw === '') {
            return null;
        }
        var value = Number(raw);
        if (!isFinite(value) || value < 0) {
            return null;
        }
        return value;
    }

    function currentScrollY() {
        var y = window.scrollY;
        if (typeof y !== 'number' || !isFinite(y) || y < 0) {
            y = window.pageYOffset;
        }
        return typeof y === 'number' && isFinite(y) && y >= 0 ? y : 0;
    }

    // 判断本次提交是否为 CSV 导出。
    // 优先使用 event.submitter；浏览器不支持时回退到当前聚焦的按钮。
    function isCsvSubmit(event) {
        var button = event.submitter;
        if (!button && document.activeElement) {
            var active = document.activeElement;
            if (active.tagName === 'BUTTON' || active.tagName === 'INPUT') {
                button = active;
            }
        }
        return !!(button && button.name === 'export'
            && button.getAttribute('value') === 'csv');
    }

    // 页面加载后恢复滚动位置。
    function restoreScroll() {
        if (safeGet(PENDING_KEY) !== '1') {
            // 没有一次性标记：首次进入、刷新或从其他页面进入，保持默认行为。
            return;
        }

        var target = readScrollY();
        // 一次性标记：先消费再恢复，任何异常都不会让下次正常访问被误滚动。
        clearRestoreState();

        if (target === null) {
            return;
        }

        // 兼容不支持 requestAnimationFrame 的环境，直接恢复一次。
        if (typeof window.requestAnimationFrame !== 'function') {
            try {
                window.scrollTo(0, target);
            } catch (error) {
                // 忽略：页面高度不足或浏览器限制时不做处理。
            }
            return;
        }

        var frames = 0;
        var lastY = -1;

        function step() {
            frames += 1;
            try {
                window.scrollTo(0, target);
            } catch (error) {
                return;
            }

            var y = currentScrollY();
            var reachedTarget = Math.abs(y - target) <= 1;
            // 页面高度不足时 scrollY 会停在最大值且不再变化，提前结束。
            var stuckAtLimit = (y === lastY && frames > 1);
            if (reachedTarget || stuckAtLimit || frames >= MAX_RESTORE_FRAMES) {
                return;
            }
            lastY = y;
            window.requestAnimationFrame(step);
        }

        window.requestAnimationFrame(step);
    }

    function init() {
        var form = document.querySelector('form[data-dashboard-filter]');
        if (!form) {
            // 非教师看板页面：不启用逻辑，顺带清理可能残留的标记。
            clearRestoreState();
            return;
        }

        // 防止脚本被意外重复加载时重复绑定事件。
        if (form.dataset.scrollBound === '1') {
            return;
        }
        form.dataset.scrollBound = '1';

        form.addEventListener('submit', function (event) {
            if (isCsvSubmit(event)) {
                // CSV 导出是文件下载，不导航当前页面，不记录滚动状态。
                clearRestoreState();
                return;
            }
            // 正常筛选提交：记录提交前的滚动位置，并放置一次性恢复标记。
            safeSet(SCROLL_KEY, String(currentScrollY()));
            safeSet(PENDING_KEY, '1');
        });

        var resetLink = form.querySelector('[data-dashboard-reset]');
        if (resetLink && resetLink.dataset.scrollBound !== '1') {
            resetLink.dataset.scrollBound = '1';
            resetLink.addEventListener('click', function () {
                // 重置筛选后回到默认顶部，不恢复旧位置。
                clearRestoreState();
            });
        }

        restoreScroll();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init, { once: true });
    } else {
        init();
    }
})();
