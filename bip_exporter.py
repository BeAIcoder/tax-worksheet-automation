#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用友BIP数据导出 RPA 脚本（全自动版）

设计原理:
  1. 脚本启动浏览器 → 自动登录（密码从环境变量读取）
  2. 自动导航菜单 → 全选账簿(包含下级) → 科目级次一至末级 → 设置期间
  3. 自动导出Excel → 下载捕获 → 按月份目录归档

  密码通过环境变量 BIP_PASSWORD 读取，不存储在配置文件中。
  已接入 main.py --all 流程（作为步骤0: BIP导出）。

用法:
  python bip_exporter.py --month 08               # 导出08月数据
  python bip_exporter.py --month 08 --type 余额表  # 仅导出余额表
  python bip_exporter.py --configure              # 配置向导
  python bip_exporter.py --probe                  # 探测界面元素(辅助配置)
  python main.py --month-dir ../08 --export       # 通过main.py调用

环境变量:
  set BIP_PASSWORD=your_password    # Windows
  export BIP_PASSWORD=your_password  # Linux/Mac

依赖:
  playwright >= 1.60
  pip install playwright && python -m playwright install chromium
"""

import sys
import os
import json
import time
import argparse
import shutil
from pathlib import Path
from datetime import datetime

# 确保能导入同目录模块
sys.path.insert(0, str(Path(__file__).parent))

# 导入日志和路径
try:
    from log_config import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)

from app_paths import app_dir, get_base_dir

CONFIG_PATH = app_dir() / "config_rpa.json"
BASE_DIR = get_base_dir()  # 2026年/


def _infer_year_from_path(path) -> int:
    """
    从路径中推断年份。
    优先匹配含"年"后缀的路径部分（如"2026年"），避免误匹配裸数字（如用户名"2019"）。
    """
    import re as _re
    p = Path(path)
    # 第一优先：匹配 "YYYY年" 格式
    for part in p.parts:
        m = _re.search(r'(\d{4})年', part)
        if m:
            return int(m.group(1))
    # 第二优先：向上找含"YYYY年"的父目录
    for parent in [p] + list(p.parents):
        m = _re.search(r'(\d{4})年', parent.name)
        if m:
            return int(m.group(1))
    # 最终fallback: 当前年份
    return datetime.now().year


def load_config():
    """加载RPA配置"""
    if not CONFIG_PATH.exists():
        logger.error(f"配置文件不存在: {CONFIG_PATH}")
        logger.info("请先运行: python bip_exporter.py --configure")
        # R26修复：原用sys.exit(1)会抛SystemExit(BaseException)，绕过GUI的except Exception导致线程静默死亡、按钮永久禁用
        # 改为raise FileNotFoundError，与main.py的TaxAutomationTool.__init__一致，GUI能正确捕获
        raise FileNotFoundError(f"BIP配置文件不存在: {CONFIG_PATH}，请先运行: python bip_exporter.py --configure")
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_config(config):
    """保存RPA配置"""
    with Path(CONFIG_PATH).open('w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    logger.info(f"配置已保存: {CONFIG_PATH}")


def interactive_configure():
    """交互式配置向导"""
    logger.info("=" * 60)
    logger.info("BIP RPA 配置向导")
    logger.info("=" * 60)

    config = load_config()

    logger.info("\n📋 当前配置:")
    logger.info(f"  登录URL: {config['bip']['login_url']}")
    logger.info(f"  菜单路径: {' → '.join(config['bip']['menu_path'])}")

    logger.info("\n请根据实际BIP界面填写以下信息（直接回车保留当前值）:")

    # 登录URL
    current = config['bip']['login_url']
    val = input(f"\n1. BIP登录URL [{current}]: ").strip()
    if val:
        config['bip']['login_url'] = val
        config['bip']['base_url'] = val

    # 菜单路径
    current_menu = ' → '.join(config['bip']['menu_path'])
    val = input(f"\n2. 余额表菜单路径（用 > 分隔）[{current_menu}]: ").strip()
    if val:
        config['bip']['menu_path'] = [m.strip() for m in val.split('>')]

    # 下载目录
    current_dl = config['download']['download_dir'] or "系统默认"
    val = input(f"\n3. 下载目录 [{current_dl}]: ").strip()
    if val:
        config['download']['download_dir'] = val

    save_config(config)

    logger.info("\n" + "=" * 60)
    logger.info("✅ 配置完成！")
    logger.info("=" * 60)
    logger.info("\n下一步:")
    logger.info("  1. 运行 python bip_exporter.py --probe 探测界面元素")
    logger.info("  2. 运行 python bip_exporter.py --month 08 开始导出")
    logger.info("\n⚠️  首次运行时，脚本会打开浏览器，你需要:")
    logger.info("  - 手动扫码/登录BIP")
    logger.info("  - 登录成功后在终端按回车继续")


def probe_interface(config):
    """探测BIP界面元素，辅助填写CSS选择器"""
    logger.info("=" * 60)
    logger.info("BIP界面探测模式")
    logger.info("=" * 60)
    logger.info()
    logger.info("此模式打开浏览器，登录后自动截图并打印页面元素信息，")
    logger.info("帮助确定config_rpa.json中的CSS选择器。")
    logger.info()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("playwright未安装，请运行: pip install playwright")
        sys.exit(1)

    with sync_playwright() as p:
        browser = None
        context = None
        try:
            browser = p.chromium.launch(headless=False,
                                         viewport=config['browser']['viewport'])
            context = browser.new_context(locale=config['browser']['locale'])
            page = context.new_page()

            logger.info(f"打开BIP: {config['bip']['login_url']}")
            page.goto(config['bip']['login_url'])

            logger.info("\n" + "=" * 60)
            logger.info("请在浏览器中完成登录，然后回到终端按回车")
            logger.info("=" * 60)
            input("登录完成后按回车继续...")

            # 截图当前页面
            screenshot_path = app_dir() / "bip_probe_screenshot.png"
            page.screenshot(path=str(screenshot_path), full_page=True)
            logger.info(f"截图已保存: {screenshot_path}")

            # 打印页面中的可点击元素
            logger.info("\n📋 页面中的按钮和菜单元素:")
            buttons = page.query_selector_all("button, a, [role='menuitem'], [role='button']")
            for i, btn in enumerate(buttons[:30]):
                text = btn.inner_text().strip()[:40]
                tag = btn.evaluate("el => el.tagName")
                cls = btn.get_attribute("class") or ""
                if text:
                    logger.info(f"  [{i}] <{tag}> '{text}' class='{cls[:50]}'")

            # 导出按钮搜索
            logger.info("\n🔍 搜索'导出'相关元素:")
            export_elements = page.query_selector_all("text=导出")
            for el in export_elements:
                text = el.inner_text().strip()
                tag = el.evaluate("el => el.tagName")
                logger.info(f"  <{tag}> '{text}'")

            logger.info(f"\n截图已保存: {screenshot_path}")
            logger.info("请根据截图和元素列表，更新 config_rpa.json 中的 selectors")

            input("\n探测完成，按回车关闭浏览器...")
        finally:
            # 确保浏览器/上下文始终被关闭（P1修复：probe_interface资源泄漏）
            try:
                if context:
                    context.close()
            except Exception:
                pass
            try:
                if browser:
                    browser.close()
            except Exception:
                pass


def export_data(config, month, export_types=None, interactive=None, month_dir_override=None):
    """
    执行导出流程

    Args:
        config: 配置dict
        month: 月份字符串（如 "08"），或完整目录路径（R16修复：支持month_dir_override）
        export_types: 要导出的类型列表，None则导出全部
        interactive: 是否交互模式（input暂停）。None=自动检测stdin.isatty()
        month_dir_override: 完整月份目录Path，优先于BASE_DIR/month（R16修复：避免路径重建bug）
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise ImportError("playwright未安装，请运行: pip install playwright && python -m playwright install chromium")

    # 自动检测交互模式：无终端时（如subprocess调用）自动禁用input
    if interactive is None:
        interactive = sys.stdin.isatty() if hasattr(sys.stdin, 'isatty') else False

    def _input(prompt):
        """交互模式下暂停等待回车，非交互模式下仅记录日志"""
        if interactive:
            return input(prompt)
        else:
            logger.info(prompt.strip())
            return ''

    # 计算属期月份（08月目录对应7月属期）
    month_num = int(month)
    period_month = month_num - 1 if month_num > 1 else 12
    # 年份优先从路径推断（复用main._infer_year_from_path逻辑），fallback到系统年份
    # R16修复：优先使用month_dir_override推断年份，避免BASE_DIR路径不匹配
    # R17防御：确保month_dir_override为Path对象（调用方可能传字符串）
    if month_dir_override is not None:
        month_dir_override = Path(month_dir_override)
    month_dir_for_year = month_dir_override if month_dir_override else BASE_DIR / month
    period_year = _infer_year_from_path(month_dir_for_year)
    if period_month == 12:
        period_year -= 1
    period_str = f"{period_year}-{period_month:02d}"
    period_display = f"{period_year}年{period_month}月"

    # 月份目录（R16修复：优先使用override路径，避免BASE_DIR重建导致路径不一致）
    month_dir = month_dir_override if month_dir_override else BASE_DIR / month
    if not month_dir.is_dir():
        month_dir.mkdir(parents=True)
        logger.info(f"创建月份目录: {month_dir}")

    logger.info("=" * 60)
    logger.info(f"BIP数据导出")
    logger.info(f"目标月份: {month}月目录")
    logger.info(f"属期: {period_display}")
    logger.info("=" * 60)

    # 确定要导出的项目
    exports = config.get('exports', [])
    if export_types:
        exports = [e for e in exports if e['name'] in export_types]

    if not exports:
        logger.warning("没有需要导出的项目")
        return

    logger.info(f"待导出项目: {[e['name'] for e in exports]}")

    # 启动浏览器
    download_dir = config['download'].get('download_dir', '')
    launch_args = {
        'headless': config['browser'].get('headless', False),
        'viewport': config['browser'].get('viewport', {'width': 1440, 'height': 900}),
    }

    with sync_playwright() as p:
        # 配置下载目录
        browser = None  # 跟踪browser对象，确保finally中正确清理（P1-4修复）
        context = None
        try:
            if download_dir:
                context = p.chromium.launch_persistent_context(
                    user_data_dir=str(Path.home() / '.bip_rpa_data'),
                    downloads_path=download_dir,
                    **launch_args
                )
            else:
                browser = p.chromium.launch(**launch_args)
                context = browser.new_context(locale=config['browser'].get('locale', 'zh-CN'))

            page = context.new_page()

            # 步骤1: 打开BIP CAS登录页
            cas_url = config['bip']['login_url'] + '/cas/login?sysid=yonbip&mode=light&casLoginType=normal&service=' + config['bip']['base_url'] + '%2Flogin_light%3Fyhtdesturl%3D%2Fyhtssoislogin%26yhtrealservice%3D' + config['bip']['base_url'] + '&locale=zh_CN&hideQr=1'
            logger.info(f"[1/4] 打开BIP登录页: {config['bip']['login_url']}")
            page.goto(cas_url, wait_until='domcontentloaded', timeout=30000)
            time.sleep(3)

            # 步骤2: 自动登录
            username = config['bip'].get('username', '')
            # 密码从环境变量读取（config中只存环境变量名）
            password_env = config['bip'].get('password_env', 'BIP_PASSWORD')
            password = os.getenv(password_env, '')

            if not password:
                logger.warning(f"⚠️  未设置环境变量 {password_env}，请运行: set {password_env}=your_password")
                logger.warning("  密码不存储在配置文件中，仅从环境变量读取")

            if username and password:
                logger.info("[2/4] 自动登录...")
                auto_logged_in = False

                try:
                    # 用友BIP CAS登录表单: #username + #password + #submit_btn_login
                    page.fill('#username', username)
                    logger.info("  用户名已填入")
                    time.sleep(0.5)

                    page.fill('#password', password)
                    logger.info("  密码已填入")
                    time.sleep(0.5)

                    page.click('#submit_btn_login')
                    logger.info("  点击登录按钮")
                    time.sleep(8)

                    # 检查登录结果: 成功后URL跳转到 /#/ 且标题变为应用名
                    current_url = page.url
                    title = page.title()
                    if '#/' in current_url or ('cas/login' not in current_url and 'ticket=' not in current_url):
                        logger.info(f"  ✅ 自动登录成功！标题: {title}")
                        auto_logged_in = True
                    elif 'ticket=' in current_url:
                        # 有ticket说明CAS认证通过，正在跳转
                        time.sleep(5)
                        if '#/' in page.url or 'cas/login' not in page.url:
                            logger.info(f"  ✅ 自动登录成功（跳转后）！标题: {page.title()}")
                            auto_logged_in = True

                    if not auto_logged_in:
                        logger.warning("  ⚠️  自动登录可能失败，请检查是否有验证码")
                        logger.warning(f"  当前URL: {page.url}")

                except Exception as e:
                    logger.warning(f"  ⚠️  自动登录异常: {e}，请手动登录")

                # 如果自动登录失败，等待人工兜底
                if not auto_logged_in:
                    logger.info("\n" + "=" * 60)
                    logger.info("⚠️  请在浏览器中手动完成登录（如有验证码/扫码）")
                    logger.info(f"    属期: {period_display}")
                    logger.info("    登录成功后，回到终端按回车继续")
                    logger.info("=" * 60)
                    _input("登录完成后按回车继续...")
            else:
                # 无凭据，纯人工登录
                logger.info("\n" + "=" * 60)
                logger.info("⚠️  请在浏览器中完成BIP登录")
                logger.info(f"    属期: {period_display}")
                logger.info("    登录成功后，回到终端按回车继续")
                logger.info("=" * 60)
                _input("登录完成后按回车继续...")

            # 步骤3: 逐项导出
            selectors = config.get('selectors', {})
            results = []

            for i, export_item in enumerate(exports):
                name = export_item['name']
                menu_selector = export_item.get('menu_selector', '')
                menu_path = export_item.get('menu_path', [])

                if not export_item.get('enabled', True):
                    logger.info(f"[3/{len(exports)}] 跳过 {name}（已禁用）")
                    results.append({'name': name, 'status': 'skipped'})
                    continue

                logger.info(f"[3/{len(exports)}] 导出 {name}...")

                try:
                    # 点击服务菜单项（用友BIP主界面菜单在滚动容器中，用JS直接点击避免viewport问题）
                    clicked = False
                    if menu_selector:
                        # 先尝试Playwright原生点击
                        try:
                            el = page.locator(menu_selector).first
                            el.scroll_into_view_if_needed(timeout=3000)
                            el.click(timeout=5000)
                            clicked = True
                            logger.info(f"  点击菜单: {name}")
                            time.sleep(3)
                        except Exception:
                            pass

                    if not clicked:
                        # fallback: JavaScript直接点击（解决元素在viewport外的问题）
                        js_click = f'''() => {{
                            const els = document.querySelectorAll('{menu_selector.replace(":has-text(", "[title=").replace(")", "]").replace("div.service-node", ".service-node")}');
                            for (const el of els) {{
                                if (el.textContent.includes('{menu_path[0] if menu_path else name}')) {{
                                    el.click();
                                    return 'clicked: ' + el.tagName;
                                }}
                            }}
                            // fallback: title属性
                            const el2 = document.querySelector('[title="{menu_path[0] if menu_path else name}"]');
                            if (el2) {{ el2.click(); return 'clicked by title'; }}
                            return 'not found';
                        }}'''
                        result = page.evaluate(js_click)
                        if 'clicked' in str(result):
                            clicked = True
                            logger.info(f"  点击菜单(JS): {name} → {result}")
                            time.sleep(3)
                        else:
                            logger.warning(f"  JS点击未找到: {result}")

                    if not clicked:
                        logger.warning(f"  菜单 '{name}' 未找到，请手动点击")
                        _input(f"  请在浏览器中手动打开 {name}，然后按回车...")

                    # 点击查询打开查询条件弹窗
                    try:
                        page.click('button:has-text("查询")', timeout=10000)
                        time.sleep(3)
                        logger.info("  查询条件弹窗已打开")
                    except Exception:
                        _input("  请手动点击'查询'按钮打开弹窗，然后按回车...")

                    # 步骤3.1: 设置查询条件
                    # 3.1a 设置科目级次为"一至末级"
                    try:
                        page.evaluate('''() => {
                            const tree = document.querySelector('.wui-tree');
                            const nodes = tree.querySelectorAll('.wui-tree-treenode');
                            for (const n of nodes) {
                                if (n.offsetParent === null) continue;
                                const title = n.querySelector('.wui-tree-title');
                                if (title && title.textContent.trim() === '科目级次') {
                                    const switcher = n.querySelector('.wui-tree-switcher');
                                    if (switcher && !n.className.includes('open')) { switcher.click(); return; }
                                }
                            }
                        }''')
                        time.sleep(1)
                        page.evaluate('''() => {
                            const allEls = document.querySelectorAll('*');
                            for (const el of allEls) {
                                if (el.offsetParent !== null && el.textContent.trim() === '一至末级') {
                                    el.click(); return;
                                }
                            }
                        }''')
                        logger.info("  科目级次: 一至末级")
                    except Exception:
                        logger.warning("  科目级次设置失败，使用默认")
                    time.sleep(1)

                    # 3.1b 账簿参照：自动选择全部账簿
                    try:
                        logger.info("  打开账簿参照弹窗...")
                        page.evaluate('''() => {
                            const icons = document.querySelectorAll('.uf-symlist.canzhaoSingle');
                            for (const icon of icons) {
                                if (icon.offsetParent !== null) { icon.click(); return 'clicked'; }
                            }
                            return 'not found';
                        }''')
                        time.sleep(5)

                        # 展开H0030节点
                        page.evaluate('''() => {
                            const treeDiv = document.querySelector('.modal-refer-tree');
                            const titles = treeDiv.querySelectorAll('.wui-tree-title');
                            for (const t of titles) {
                                if (t.textContent.includes('H0030') && !t.textContent.includes('H00300')) {
                                    const node = t.closest('.wui-tree-treenode');
                                    if (node) {
                                        const sw = node.querySelector('.wui-tree-switcher');
                                        if (sw) { sw.click(); return 'expanded'; }
                                    }
                                }
                            }
                            return 'not found';
                        }''')
                        time.sleep(3)

                        # 点击"包含下级"选择全部账簿
                        page.evaluate('''() => {
                            const treeDiv = document.querySelector('.modal-refer-tree');
                            const all = treeDiv.querySelectorAll('*');
                            for (const el of all) {
                                if (el.textContent.trim() === '包含下级') { el.click(); return 'clicked'; }
                            }
                            return 'not found';
                        }''')
                        time.sleep(3)

                        # 验证选中数量
                        nodes_info = page.evaluate('''() => {
                            const treeDiv = document.querySelector('.modal-refer-tree');
                            const nodes = treeDiv.querySelectorAll('.wui-tree-treenode');
                            const selected = Array.from(nodes).filter(n => n.offsetParent !== null && n.className.includes('selected'));
                            return {total: nodes.length, selected: selected.length};
                        }''')
                        logger.info(f"  账簿选中: {nodes_info['selected']}个")

                        # 点击确定
                        page.evaluate('''() => {
                            const footer = document.querySelector('.refer-modal-footer-box');
                            if (footer) {
                                const btns = footer.querySelectorAll('button, a');
                                for (const btn of btns) { if (btn.textContent.trim() === '确定') { btn.click(); return; } }
                            }
                        }''')
                        time.sleep(3)
                        logger.info("  ✅ 账簿参照已确定")
                    except Exception as e:
                        logger.warning(f"  ⚠️  账簿自动选择失败: {e}")
                        _input("  请手动选择全部账簿后按回车继续...")

                    # 3.1c 期间设置：修改readonly input值为属期
                    # BIP默认预填当前月，需要改成属期（period_str = 上一个月）
                    # 用动态变量替换，避免硬编码
                    try:
                        # 计算BIP预填的期间（当前自然月）
                        now = datetime.now()
                        bip_default_period = f"{now.year}-{now.month:02d}"
                        js_code = f'''() => {{
                            const inputs = document.querySelectorAll('input');
                            let modified = 0;
                            for (const inp of inputs) {{
                                if (inp.offsetParent !== null && inp.value && inp.value.includes('{bip_default_period}')) {{
                                    inp.readOnly = false;
                                    inp.value = '{period_str}';
                                    const tracker = inp._valueTracker;
                                    if (tracker) {{ tracker.setValue('{bip_default_period}'); }}
                                    inp.dispatchEvent(new Event('input', {{bubbles: true}}));
                                    inp.dispatchEvent(new Event('change', {{bubbles: true}}));
                                    inp.dispatchEvent(new FocusEvent('blur', {{bubbles: true}}));
                                    modified++;
                                }}
                            }}
                            return modified;
                        }}'''
                        modified_count = page.evaluate(js_code)
                        time.sleep(2)
                        if modified_count == 0:
                            logger.warning(f"  ⚠️  期间设置可能失败！未匹配到默认值{bip_default_period}，请人工确认期间为{period_str}")
                        else:
                            logger.info(f"  期间已设置为: {period_str} (替换{modified_count}处默认值{bip_default_period})")
                    except Exception as e:
                        logger.warning(f"  期间设置失败: {e}，使用默认值")

                    # 3.2 点击查询
                    logger.info("  点击查询...")
                    page.evaluate('''() => {
                        const btns = document.querySelectorAll('.wui-modal-content button');
                        for (const btn of btns) { if (btn.textContent.trim() === '查询') { btn.click(); return; } }
                    }''')
                    time.sleep(12)
                    logger.info("  ✅ 查询完成")

                    # 步骤3.3: 导出（使用page.expect_download）
                    logger.info("  开始导出...")
                    dl_path = Path(download_dir) if download_dir else Path.home() / 'Downloads'
                    # 快照所有已有文件名（不做mtime过滤，避免漏掉旧文件被误当新文件，P1-5修复）
                    before_files = set()
                    try:
                        for f in dl_path.glob('*.xls*'):
                            try:
                                before_files.add(f.name)
                            except Exception:
                                pass
                    except Exception:
                        pass

                    captured_download = []

                    try:
                        with page.expect_download(timeout=120000) as dl_info:
                            # 点击导出按钮
                            page.evaluate('''() => {
                                const btns = document.querySelectorAll('button');
                                for (const btn of btns) {
                                    if (btn.textContent.trim() === '导出' && btn.offsetParent !== null) {
                                        btn.click(); return 'clicked';
                                    }
                                }
                                return 'not found';
                            }''')
                            time.sleep(3)

                            # 点击导出Excel
                            page.evaluate('''() => {
                                const items = document.querySelectorAll('li.wui-dropdown-menu-item, .wui-dropdown-menu-item, .ant-dropdown-menu-item');
                                for (const item of items) {
                                    if (item.textContent.trim() === '导出Excel') { item.click(); return 'clicked'; }
                                }
                                return 'not found';
                            }''')
                            time.sleep(3)

                            # 点击导出设置弹窗的确定
                            page.evaluate('''() => {
                                const modals = document.querySelectorAll('.wui-modal-content');
                                for (const modal of modals) {
                                    if (modal.offsetParent !== null) {
                                        const btns = modal.querySelectorAll('button');
                                        for (const btn of btns) { if (btn.textContent.trim() === '确定') { btn.click(); return; } }
                                    }
                                }
                            }''')
                            time.sleep(2)
                            logger.info("  导出确定已点击，等待下载...")

                        download = dl_info.value
                        captured_download.append(download)
                        logger.info(f"  ✅ 下载捕获: {download.suggested_filename}")
                    except Exception as e:
                        logger.warning(f"  下载超时: {e}，尝试从下载目录恢复...")

                    # 保存下载文件（避免文件名冲突）
                    if captured_download:
                        dl = captured_download[0]
                        suggested = dl.suggested_filename
                        # R16修复：避免文件名冗余（如"BIP科目辅助余额表_科目辅助余额表.xlsx"）
                        if name and name in Path(suggested).stem:
                            base_name = f"BIP{suggested}"
                        else:
                            base_name = f"BIP{name}_{suggested}"
                        save_path = month_dir / base_name
                        # 文件名冲突时添加时间戳后缀
                        if save_path.exists():
                            stem = Path(base_name).stem
                            ext = Path(base_name).suffix
                            save_path = month_dir / f"{stem}_{datetime.now().strftime('%H%M%S')}{ext}"
                            logger.info(f"  文件已存在，重命名为: {save_path.name}")
                        try:
                            dl.save_as(str(save_path))
                            size = save_path.stat().st_size
                            logger.info(f"  ✅ 已保存: {save_path.name} ({size:,} bytes)")
                            results.append({'name': name, 'status': 'success', 'file': str(save_path)})
                        except Exception as e:
                            logger.warning(f"  保存失败: {e}")
                            results.append({'name': name, 'status': 'downloaded_not_saved'})
                    else:
                        # 备选：检查下载目录（仅取导出后新增的文件）
                        new_files = []
                        try:
                            for f in dl_path.glob('*.xls*'):
                                if f.name not in before_files:
                                    try:
                                        new_files.append(f)
                                    except Exception:
                                        pass
                        except Exception:
                            pass
                        if new_files:
                            latest = max(new_files, key=lambda f: f.stat().st_mtime)
                            base_name = f"BIP{name}_{latest.name}"
                            dest = month_dir / base_name
                            if dest.exists():
                                stem = Path(base_name).stem
                                ext = Path(base_name).suffix
                                dest = month_dir / f"{stem}_{datetime.now().strftime('%H%M%S')}{ext}"
                            shutil.move(str(latest), str(dest))
                            logger.info(f"  ✅ 从下载目录移动: {dest.name}")
                            results.append({'name': name, 'status': 'success', 'file': str(dest)})
                        else:
                            logger.warning(f"  ⚠️  未检测到下载文件")
                            results.append({'name': name, 'status': 'failed'})

                except Exception as e:
                    logger.error(f"  ❌ 导出 {name} 失败: {e}")
                    results.append({'name': name, 'status': 'failed', 'error': str(e)})
                    _input(f"  手动导出 {name} 后按回车继续...")

            # 步骤4: 验证导出结果
            logger.info("[4/4] 导出结果验证")
            logger.info("\n" + "=" * 60)
            logger.info("导出结果汇总:")
            for r in results:
                status_icon = {'success': '✅', 'failed': '❌', 'skipped': '⏭️', 'manual': '✋'}.get(r['status'], '?')
                logger.info(f"  {status_icon} {r['name']}: {r['status']}")
            logger.info("=" * 60)

            # 检查文件发现
            logger.info("运行 file_finder 验证文件发现...")
            from file_finder import discover_month_files
            discovered = discover_month_files(month_dir)
            logger.info()

            _input("\n全部完成，按回车关闭浏览器...")

        finally:
            # 确保浏览器/上下文始终被关闭（P1-4修复：资源泄漏防护）
            try:
                if context:
                    context.close()
            except Exception:
                pass
            try:
                if browser:
                    browser.close()
            except Exception:
                pass


def main():
    parser = argparse.ArgumentParser(
        description='用友BIP数据导出 RPA 脚本（全自动版）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python bip_exporter.py --configure          # 配置向导
  python bip_exporter.py --probe             # 探测界面元素
  python bip_exporter.py --month 08          # 导出08月全部3类文件
  python bip_exporter.py --month 08 --type 余额表  # 仅导出余额表
  python bip_exporter.py --month 08 --type 余额表,应交税费辅助明细账

流程:
  1. 脚本启动浏览器，打开BIP登录页
  2. 用户手动扫码/登录BIP（脚本不存储密码）
  3. 登录后按回车，脚本自动导航菜单并导出
  4. 下载文件自动归档到月份目录
        """)
    parser.add_argument('--configure', action='store_true',
                        help='交互式配置向导')
    parser.add_argument('--probe', action='store_true',
                        help='探测BIP界面元素（辅助配置）')
    parser.add_argument('--month', '-m', help='月份编号（如 08）')
    parser.add_argument('--type', '-t',
                        help='导出类型（逗号分隔，如 余额表,应交税费辅助明细账）')

    args = parser.parse_args()

    if args.configure:
        interactive_configure()
        return

    if args.probe:
        config = load_config()
        probe_interface(config)
        return

    if not args.month:
        logger.info("用法: python bip_exporter.py --month 08")
        logger.info("帮助: python bip_exporter.py --help")
        sys.exit(1)

    config = load_config()
    export_types = args.type.split(',') if args.type else None
    export_data(config, args.month, export_types)


if __name__ == '__main__':
    main()
