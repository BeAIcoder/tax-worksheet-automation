# -*- coding: utf-8 -*-
"""
税金底稿自动化系统 - 终极优化版GUI应用程序
标签切换功能全面优化，达到五星用户体验标准
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
import json
import logging
import threading
from datetime import datetime

from business_names import COMPANY_FULL


class GUILogHandler(logging.Handler):
    """将日志转发到GUI日志区域的Handler（R27新增）。

    工作线程中 tool.run_all() 的 logger.info() 默认只输出到 stdout，
    GUI日志区看不到。本Handler将日志通过 root.after() 转发到主线程，
    由 UltimateTaxWorksheetGUI.log() 写入日志文本框，实现线程安全。

    注意：emit 在工作线程中被调用，绝不能直接操作Tkinter组件，
    必须用 self.app.root.after(0, ...) 调度到主线程执行。
    """

    def __init__(self, app):
        super().__init__()
        self.app = app

    def emit(self, record):
        try:
            msg = record.getMessage()
            # 通过root.after转发到主线程，线程安全
            self.app.root.after(0, lambda m=msg: self.app.log(m))
        except Exception:
            # GUI关闭或root已销毁时忽略（daemon线程会自然退出）
            pass


class UltimateTaxWorksheetGUI:
    """终极优化版税金底稿GUI应用 - 五星用户体验"""
    
    # 优化后的色彩方案 - 专业舒适配色
    COLORS = {
        'primary': '#1890FF',
        'primary_hover': '#40A9FF',
        'primary_active': '#096DD9',
        'success': '#52C41A',
        'success_hover': '#73D13D',
        'warning': '#FAAD14',
        'warning_hover': '#FFC53D',
        'danger': '#FF4D4F',
        'danger_hover': '#FF7875',
        'background': '#F0F2F5',
        'surface': '#FFFFFF',
        'surface_hover': '#FAFAFA',
        'text_primary': '#262626',
        'text_secondary': '#595959',
        'text_tertiary': '#8C8C8C',
        'border': '#D9D9D9',
        'border_light': '#F0F0F0',
        'shadow': 'rgba(0, 0, 0, 0.08)',
        'tab_selected_bg': '#E6F7FF',
        'tab_selected_border': '#1890FF'
    }
    
    def __init__(self, root):
        self.root = root
        self.root.title("税金底稿自动化系统")
        self.root.geometry("1050x800")
        self.root.minsize(950, 700)

        self.selected_data_source = None
        self.selected_data_files = []
        self.selected_tax_worksheet = None
        self.selection_history = []
        self.current_tab = 0
        self._running = False  # 工作流执行中标志，防止重复触发（P1-3修复）
        
        self.setup_window()
        self.setup_styles()
        self.setup_ui()
        self.load_previous_selections()
        self._setup_gui_log_handler()
    
    def setup_window(self):
        """设置窗口属性"""
        self.root.configure(bg=self.COLORS['background'])
        
        # 尝试设置窗口图标（如果存在图标文件）
        try:
            from app_paths import resource_path
            icon_path = resource_path('icon.ico')
            if icon_path.exists():
                self.root.iconbitmap(str(icon_path))
        except Exception:
            # 如果图标文件不存在或加载失败，使用默认图标
            pass

    def _setup_gui_log_handler(self):
        """注册GUILogHandler到root logger（R27新增，R30增强DEBUG支持）。

        在setup_ui之后调用（此时self.log_text已存在），将工作线程中
        tool.run_all() 的 logger.info() 日志转发到GUI日志区域。
        DEBUG模式(TAX_DEBUG=1)下级别设为DEBUG，显示详细调试信息。
        """
        root_logger = logging.getLogger()
        # 避免重复注册（如GUI重启时）
        for h in root_logger.handlers:
            if isinstance(h, GUILogHandler):
                return
        gui_handler = GUILogHandler(self)
        # R30增强：DEBUG模式下GUI也显示DEBUG级别日志
        import os
        is_debug = os.environ.get('TAX_DEBUG', '').lower() in ('1', 'true', 'yes', 'on')
        gui_handler.setLevel(logging.DEBUG if is_debug else logging.INFO)
        root_logger.addHandler(gui_handler)

        # R30增强：在日志区显示日志文件路径，方便用户查找
        try:
            from log_config import get_log_file_path
            log_path = get_log_file_path()
            self.log(f"📁 日志文件: {log_path}")
            if is_debug:
                self.log("🔍 DEBUG模式已启用（TAX_DEBUG=1），显示详细调试信息")
        except Exception:
            pass
    
    def setup_styles(self):
        """设置高级样式系统"""
        style = ttk.Style()
        
        style.theme_use('clam')
        
        style.configure('Ultimate.TFrame', 
                       background=self.COLORS['background'])
        
        style.configure('Ultimate.TLabel',
                       background=self.COLORS['background'],
                       foreground=self.COLORS['text_primary'],
                       font=('Microsoft YaHei UI', 10))
        
        style.configure('Ultimate.Title.TLabel',
                       background=self.COLORS['background'],
                       foreground=self.COLORS['text_primary'],
                       font=('Microsoft YaHei UI', 22, 'bold'))
        
        style.configure('Ultimate.Subtitle.TLabel',
                       background=self.COLORS['background'],
                       foreground=self.COLORS['text_secondary'],
                       font=('Microsoft YaHei UI', 12))
        
        style.configure('Ultimate.Section.TLabel',
                       background=self.COLORS['background'],
                       foreground=self.COLORS['text_primary'],
                       font=('Microsoft YaHei UI', 14, 'bold'))
        
        style.configure('Ultimate.Info.TLabel',
                       background=self.COLORS['background'],
                       foreground=self.COLORS['text_tertiary'],
                       font=('Microsoft YaHei UI', 9))
        
        style.configure('Ultimate.TButton',
                       background=self.COLORS['primary'],
                       foreground='white',
                       font=('Microsoft YaHei UI', 10),
                       borderwidth=0,
                       focuscolor='none',
                       relief='flat',
                       padding=(18, 10))
        style.map('Ultimate.TButton',
                  background=[('pressed', self.COLORS['primary_active']),
                             ('active', self.COLORS['primary_hover']),
                             ('disabled', self.COLORS['border'])],
                  foreground=[('disabled', self.COLORS['text_tertiary'])])
        
        style.configure('Ultimate.Success.TButton',
                       background=self.COLORS['success'],
                       foreground='white',
                       font=('Microsoft YaHei UI', 11, 'bold'),
                       borderwidth=0,
                       focuscolor='none',
                       relief='flat',
                       padding=(25, 12))
        style.map('Ultimate.Success.TButton',
                  background=[('pressed', self.COLORS['success']),
                             ('active', self.COLORS['success_hover'])])
        
        style.configure('Ultimate.TEntry',
                       fieldbackground=self.COLORS['surface'],
                       foreground=self.COLORS['text_primary'],
                       bordercolor=self.COLORS['border'],
                       borderwidth=1,
                       insertcolor=self.COLORS['primary'],
                       relief='solid',
                       padding=(12, 10))
        style.map('Ultimate.TEntry',
                  fieldbackground=[('focus', self.COLORS['surface']),
                                  ('!focus', self.COLORS['surface'])],
                  bordercolor=[('focus', self.COLORS['primary']),
                              ('!focus', self.COLORS['border'])])
        
        style.configure('Ultimate.TNotebook',
                       background=self.COLORS['background'],
                       borderwidth=0)
        
        style.configure('Ultimate.TNotebook.Tab',
                       background=self.COLORS['surface'],
                       foreground=self.COLORS['text_secondary'],
                       padding=(28, 16),
                       font=('Microsoft YaHei UI', 11),
                       borderwidth=0,
                       relief='flat')
        
        style.map('Ultimate.TNotebook.Tab',
                  background=[('selected', self.COLORS['tab_selected_bg']),
                             ('active', self.COLORS['surface_hover']),
                             ('!selected', self.COLORS['surface'])],
                  foreground=[('selected', self.COLORS['primary']),
                             ('active', self.COLORS['text_primary']),
                             ('!selected', self.COLORS['text_secondary'])],
                  focuscolor=[('selected', ''), ('!selected', '')],
                  bordercolor=[('selected', self.COLORS['tab_selected_border']),
                              ('!selected', self.COLORS['border_light'])])
        
        style.configure('Ultimate.TLabelframe',
                       background=self.COLORS['surface'],
                       bordercolor=self.COLORS['border_light'],
                       borderwidth=1,
                       relief='solid')
        style.configure('Ultimate.TLabelframe.Label',
                       background=self.COLORS['surface'],
                       foreground=self.COLORS['primary'],
                       font=('Microsoft YaHei UI', 11, 'bold'))
        
        style.configure('Ultimate.Horizontal.TSeparator',
                       background=self.COLORS['border_light'])
    
    def setup_ui(self):
        """设置用户界面 - 五星体验设计"""
        main_container = ttk.Frame(self.root, style='Ultimate.TFrame', padding="30")
        main_container.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_container.columnconfigure(0, weight=1)
        main_container.rowconfigure(2, weight=1)
        
        self.create_header(main_container)
        self.create_notebook(main_container)
        self.create_action_area(main_container)
        self.create_log_area(main_container)
        
        self.setup_keyboard_navigation()
    
    def create_header(self, parent):
        """创建头部区域"""
        header_frame = ttk.Frame(parent, style='Ultimate.TFrame')
        header_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 30))
        
        title_label = ttk.Label(
            header_frame,
            text="税金底稿自动化系统",
            style='Ultimate.Title.TLabel'
        )
        title_label.grid(row=0, column=0, sticky=tk.W)
        
        subtitle_label = ttk.Label(
            header_frame,
            text="智能选择 · 高效填报 · 安全可靠",
            style='Ultimate.Subtitle.TLabel'
        )
        subtitle_label.grid(row=1, column=0, sticky=tk.W, pady=(8, 0))
    
    def create_notebook(self, parent):
        """创建优化后的标签页控件"""
        notebook_container = ttk.Frame(parent, style='Ultimate.TFrame')
        notebook_container.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 30))
        
        self.notebook = ttk.Notebook(notebook_container, style='Ultimate.TNotebook')
        self.notebook.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        self.create_data_source_tab(self.notebook)
        self.create_tax_worksheet_tab(self.notebook)
        self.create_annual_settlement_tab(self.notebook)
        
        self.notebook.bind('<<NotebookTabChanged>>', self.on_tab_changed)
        
        notebook_container.columnconfigure(0, weight=1)
        notebook_container.rowconfigure(0, weight=1)
    
    def on_tab_changed(self, event):
        """标签切换事件 - 优化的交互反馈"""
        tab_index = self.notebook.index(self.notebook.select())
        self.current_tab = tab_index
        
        tab_names = ['数据源选择', '税金底稿选择', '汇算清缴']
        if tab_index < len(tab_names):
            self.log(f"📑 切换到: {tab_names[tab_index]}")
            self.update_status(f"当前: {tab_names[tab_index]}")
    
    def create_data_source_tab(self, notebook):
        """创建数据源选择标签页 - 优化设计"""
        data_frame = ttk.Frame(notebook, style='Ultimate.TFrame', padding="25")
        notebook.add(data_frame, text="  📊 数据源选择  ")
        
        ttk.Label(
            data_frame,
            text="选择数据源",
            style='Ultimate.Section.TLabel'
        ).grid(row=0, column=0, columnspan=3, sticky=tk.W, pady=(0, 20))
        
        ttk.Separator(data_frame, orient='horizontal', style='Ultimate.Horizontal.TSeparator').grid(
            row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 25)
        )
        
        dir_frame = ttk.LabelFrame(data_frame, text="  📁 方式一：选择表格目录  ", 
                                  style='Ultimate.TLabelframe', padding="20")
        dir_frame.grid(row=2, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 25))
        
        ttk.Label(
            dir_frame,
            text="选择包含基础数据的文件夹，系统将自动扫描目录中的Excel文件",
            style='Ultimate.Info.TLabel'
        ).grid(row=0, column=0, columnspan=3, sticky=tk.W, pady=(0, 15))
        
        self.dir_path_var = tk.StringVar()
        dir_entry = ttk.Entry(
            dir_frame,
            textvariable=self.dir_path_var,
            style='Ultimate.TEntry',
            width=55
        )
        dir_entry.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), padx=(0, 15))
        
        ttk.Button(
            dir_frame,
            text="📂 浏览目录",
            command=self.browse_directory,
            style='Ultimate.TButton'
        ).grid(row=1, column=2, sticky=tk.W)
        
        dir_frame.columnconfigure(0, weight=1)
        
        or_label = ttk.Label(
            data_frame,
            text="— 或 —",
            style='Ultimate.Info.TLabel'
        )
        or_label.grid(row=3, column=0, columnspan=3, pady=20)
        
        files_frame = ttk.LabelFrame(data_frame, text="  📄 方式二：选择数据文件  ", 
                                    style='Ultimate.TLabelframe', padding="20")
        files_frame.grid(row=4, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 20))
        
        ttk.Label(
            files_frame,
            text="支持选择单个或多个Excel/CSV文件作为数据源",
            style='Ultimate.Info.TLabel'
        ).grid(row=0, column=0, columnspan=3, sticky=tk.W, pady=(0, 15))
        
        self.files_listbox = tk.Listbox(
            files_frame,
            height=9,
            selectmode=tk.EXTENDED,
            bg=self.COLORS['surface'],
            fg=self.COLORS['text_primary'],
            selectbackground=self.COLORS['primary'],
            selectforeground='white',
            borderwidth=1,
            relief='solid',
            font=('Microsoft YaHei UI', 10),
            highlightthickness=0,
            activestyle='none'
        )
        self.files_listbox.grid(
            row=1, column=0, columnspan=2,
            sticky=(tk.W, tk.E, tk.N, tk.S),
            padx=(0, 15)
        )
        
        files_scrollbar = ttk.Scrollbar(
            files_frame,
            orient=tk.VERTICAL,
            command=self.files_listbox.yview
        )
        files_scrollbar.grid(row=1, column=1, sticky=(tk.N, tk.S, tk.E))
        self.files_listbox.config(yscrollcommand=files_scrollbar.set)
        
        buttons_frame = ttk.Frame(files_frame, style='Ultimate.TFrame')
        buttons_frame.grid(row=1, column=2, sticky=(tk.N, tk.S))
        
        ttk.Button(
            buttons_frame,
            text="➕ 添加文件",
            command=self.add_files,
            style='Ultimate.TButton'
        ).grid(row=0, column=0, sticky=tk.W, pady=(0, 10))
        
        ttk.Button(
            buttons_frame,
            text="➖ 移除选中",
            command=self.remove_selected_files,
            style='Ultimate.TButton'
        ).grid(row=1, column=0, sticky=tk.W, pady=(0, 10))
        
        ttk.Button(
            buttons_frame,
            text="🗑️  清空列表",
            command=self.clear_files_list,
            style='Ultimate.TButton'
        ).grid(row=2, column=0, sticky=tk.W)
        
        files_frame.columnconfigure(0, weight=1)
        files_frame.rowconfigure(1, weight=1)
        
        format_label = ttk.Label(
            data_frame,
            text="✅ 支持的文件格式：Excel (.xlsx, .xls), CSV (.csv)",
            style='Ultimate.Info.TLabel'
        )
        format_label.grid(row=5, column=0, columnspan=3, sticky=tk.W, pady=(5, 0))
        
        data_frame.columnconfigure(0, weight=1)
        data_frame.rowconfigure(4, weight=1)
    
    def create_tax_worksheet_tab(self, notebook):
        """创建税金底稿选择标签页 - 优化设计"""
        worksheet_frame = ttk.Frame(notebook, style='Ultimate.TFrame', padding="25")
        notebook.add(worksheet_frame, text="  📝 税金底稿选择  ")
        
        ttk.Label(
            worksheet_frame,
            text="选择税金底稿模板",
            style='Ultimate.Section.TLabel'
        ).grid(row=0, column=0, columnspan=3, sticky=tk.W, pady=(0, 20))
        
        ttk.Separator(worksheet_frame, orient='horizontal', style='Ultimate.Horizontal.TSeparator').grid(
            row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 25)
        )
        
        select_frame = ttk.LabelFrame(worksheet_frame, text="  📑 从本地文件选择  ", 
                                       style='Ultimate.TLabelframe', padding="20")
        select_frame.grid(row=2, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 25))
        
        ttk.Label(
            select_frame,
            text="选择已准备好的税金底稿Excel模板文件",
            style='Ultimate.Info.TLabel'
        ).grid(row=0, column=0, columnspan=3, sticky=tk.W, pady=(0, 15))
        
        self.worksheet_path_var = tk.StringVar()
        worksheet_entry = ttk.Entry(
            select_frame,
            textvariable=self.worksheet_path_var,
            style='Ultimate.TEntry',
            width=55
        )
        worksheet_entry.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), padx=(0, 15))
        
        ttk.Button(
            select_frame,
            text="📄 浏览文件",
            command=self.browse_worksheet,
            style='Ultimate.TButton'
        ).grid(row=1, column=2, sticky=tk.W)
        
        select_frame.columnconfigure(0, weight=1)
        
        ttk.Label(
            worksheet_frame,
            text="✅ 支持的格式：Excel (.xlsx, .xls)",
            style='Ultimate.Info.TLabel'
        ).grid(row=3, column=0, columnspan=3, sticky=tk.W, pady=(5, 25))
        
        info_frame = ttk.LabelFrame(worksheet_frame, text="  💡 选择说明  ", 
                                     style='Ultimate.TLabelframe', padding="20")
        info_frame.grid(row=4, column=0, columnspan=3, sticky=(tk.W, tk.E))
        
        info_text = (
            "1. 可以选择单个Excel文件作为数据源，也可以选择包含多个数据文件的目录\n"
            "2. 税金底稿模板需要是标准的Excel格式 (.xlsx 或 .xls)\n"
            "3. 确认选择后，点击「🚀 执行全流程」开始自动化处理\n"
            "4. 所有操作都有详细的日志记录，方便您查看和追溯\n"
            "5. 支持键盘快捷键：Ctrl+Tab 切换标签，Enter 确认选择"
        )
        
        info_label = ttk.Label(
            info_frame,
            text=info_text,
            style='Ultimate.Info.TLabel',
            justify=tk.LEFT
        )
        info_label.grid(row=0, column=0, sticky=tk.W)
        
        worksheet_frame.columnconfigure(0, weight=1)

    # ==================== 年度汇算清缴页签（阶段C） ====================
    def create_annual_settlement_tab(self, notebook):
        """创建年度汇算清缴标签页 - 聚合残保金/纳税调整/亏损结转/企业所得税"""
        annual_frame = ttk.Frame(notebook, style='Ultimate.TFrame', padding="25")
        notebook.add(annual_frame, text="  📋 汇算清缴  ")

        ttk.Label(
            annual_frame,
            text="年度汇算清缴（残保金 · 纳税调整 · 亏损弥补 · 企业所得税）",
            style='Ultimate.Section.TLabel'
        ).grid(row=0, column=0, columnspan=4, sticky=tk.W, pady=(0, 20))

        ttk.Separator(annual_frame, orient='horizontal', style='Ultimate.Horizontal.TSeparator').grid(
            row=1, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(0, 25)
        )

        # —— 企业信息 ——
        ent_frame = ttk.LabelFrame(annual_frame, text="  🏢 企业信息  ",
                                   style='Ultimate.TLabelframe', padding="15")
        ent_frame.grid(row=2, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(0, 15))

        self.annual_ent_name = tk.StringVar(value=f"{COMPANY_FULL}（汇总）")
        self.annual_tax_year = tk.StringVar(value="2026")
        self.annual_is_high_tech = tk.BooleanVar(value=False)

        ttk.Label(ent_frame, text="企业名称", style='Ultimate.TLabel').grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(ent_frame, textvariable=self.annual_ent_name, style='Ultimate.TEntry', width=40
                  ).grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(8, 20))
        ttk.Label(ent_frame, text="汇算年度", style='Ultimate.TLabel').grid(row=0, column=2, sticky=tk.W)
        ttk.Entry(ent_frame, textvariable=self.annual_tax_year, style='Ultimate.TEntry', width=10
                  ).grid(row=0, column=3, sticky=tk.W, padx=(8, 0))
        ttk.Checkbutton(ent_frame, text="高新技术企业", variable=self.annual_is_high_tech,
                        style='Ultimate.TCheckbutton').grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=(8, 0))
        ent_frame.columnconfigure(1, weight=1)

        # —— 残保金 ——
        dpf_frame = ttk.LabelFrame(annual_frame, text="  ♿ 残疾人就业保障金  ",
                                   style='Ultimate.TLabelframe', padding="15")
        dpf_frame.grid(row=3, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(0, 15))

        self.annual_dpf_emp = tk.StringVar(value="120")
        self.annual_dpf_disabled = tk.StringVar(value="0")
        self.annual_dpf_wage = tk.StringVar(value="80000")

        ttk.Label(dpf_frame, text="上年职工人数", style='Ultimate.TLabel').grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(dpf_frame, textvariable=self.annual_dpf_emp, style='Ultimate.TEntry', width=12
                  ).grid(row=0, column=1, sticky=tk.W, padx=(8, 20))
        ttk.Label(dpf_frame, text="实际残疾人数", style='Ultimate.TLabel').grid(row=0, column=2, sticky=tk.W)
        ttk.Entry(dpf_frame, textvariable=self.annual_dpf_disabled, style='Ultimate.TEntry', width=12
                  ).grid(row=0, column=3, sticky=tk.W, padx=(8, 20))
        ttk.Label(dpf_frame, text="上年职工年均工资", style='Ultimate.TLabel').grid(row=0, column=4, sticky=tk.W)
        ttk.Entry(dpf_frame, textvariable=self.annual_dpf_wage, style='Ultimate.TEntry', width=14
                  ).grid(row=0, column=5, sticky=tk.W, padx=(8, 0))
        dpf_frame.columnconfigure(1, weight=1)

        # —— 年度财务数据 ——
        fin_frame = ttk.LabelFrame(annual_frame, text="  📊 年度财务数据（元）  ",
                                   style='Ultimate.TLabelframe', padding="15")
        fin_frame.grid(row=4, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(0, 15))

        fields = [
            ("营业收入", "annual_revenue", "100000000"),
            ("利润总额", "annual_profit", "5000000"),
            ("工资薪金总额", "annual_wages", "8000000"),
            ("业务招待费", "annual_entertainment", "300000"),
            ("广告费", "annual_advertising", "1000000"),
            ("职工福利费", "annual_welfare", "1000000"),
            ("工会经费", "annual_union", "150000"),
            ("职工教育经费", "annual_education", "500000"),
            ("公益性捐赠", "annual_donation", "200000"),
            ("研发费用", "annual_rd", "2000000"),
        ]
        self._annual_entries = {}
        for idx, (label, key, default) in enumerate(fields):
            r, c = divmod(idx, 2)
            row = r * 2 + (0 if c == 0 else 1)
            col = 0 if c == 0 else 3
            ttk.Label(fin_frame, text=label, style='Ultimate.TLabel').grid(
                row=row, column=col, sticky=tk.W, padx=(0, 8), pady=(4, 0))
            var = tk.StringVar(value=default)
            self._annual_entries[key] = var
            ttk.Entry(fin_frame, textvariable=var, style='Ultimate.TEntry', width=18
                      ).grid(row=row, column=col + 1, sticky=tk.W, padx=(0, 30), pady=(4, 0))
        fin_frame.columnconfigure(1, weight=1)
        fin_frame.columnconfigure(4, weight=1)

        # —— 操作区 ——
        btn_frame = ttk.Frame(annual_frame, style='Ultimate.TFrame')
        btn_frame.grid(row=5, column=0, columnspan=4, sticky=tk.W, pady=(5, 0))

        ttk.Button(
            btn_frame,
            text="🧮 生成年度汇算清缴底稿",
            command=self.run_annual_report,
            style='Ultimate.Success.TButton'
        ).pack(side=tk.LEFT)

        ttk.Label(
            btn_frame,
            text="结果将输出到下方日志区，并生成 Excel 底稿到『生成的底稿/年度汇算清缴/』",
            style='Ultimate.Info.TLabel'
        ).pack(side=tk.LEFT, padx=(15, 0))

        annual_frame.columnconfigure(0, weight=1)
        annual_frame.columnconfigure(3, weight=1)

    def run_annual_report(self):
        """执行年度汇算清缴 — 后台线程避免GUI卡死（阶段C）"""
        self.log("=" * 65)
        self.log("📋 开始年度汇算清缴计算...")
        self.log("=" * 65)
        self.update_status("🧮 正在计算年度汇算清缴...")
        self._set_buttons_enabled(False)

        def _task():
            try:
                # 延迟导入引擎，避免月度流程依赖年度包
                from annual_report import (
                    AnnualFinancialData, AnnualEnterpriseInfo,
                    AnnualSettlementEngine, export_excel,
                )

                def _f(var: tk.StringVar) -> float:
                    try:
                        return float(var.get().strip() or 0)
                    except ValueError:
                        return 0.0

                fd = AnnualFinancialData(
                    enterprise_name=self.annual_ent_name.get().strip(),
                    tax_year=int(self.annual_tax_year.get().strip() or 0),
                    previous_year_employees=int(_f(self.annual_dpf_emp)),
                    actual_disabled_employees=int(_f(self.annual_dpf_disabled)),
                    previous_year_average_wage=_f(self.annual_dpf_wage),
                    sales_revenue=_f(self._annual_entries["annual_revenue"]),
                    total_profit=_f(self._annual_entries["annual_profit"]),
                    total_wages=_f(self._annual_entries["annual_wages"]),
                    entertainment_expense=_f(self._annual_entries["annual_entertainment"]),
                    advertising_expense=_f(self._annual_entries["annual_advertising"]),
                    welfare_expense=_f(self._annual_entries["annual_welfare"]),
                    union_expense=_f(self._annual_entries["annual_union"]),
                    education_expense=_f(self._annual_entries["annual_education"]),
                    donation_expense=_f(self._annual_entries["annual_donation"]),
                    rd_expense=_f(self._annual_entries["annual_rd"]),
                    total_income=_f(self._annual_entries["annual_revenue"]),
                    accounting_profit=_f(self._annual_entries["annual_profit"]),
                )
                einfo = AnnualEnterpriseInfo(
                    annual_income=_f(self._annual_entries["annual_profit"]),
                    is_high_tech=self.annual_is_high_tech.get(),
                )

                engine = AnnualSettlementEngine()
                result = engine.run(fd, einfo)
                report = engine.generate_text_report(result)

                # 输出日志（逐行）
                for line in report.splitlines():
                    self.log(line)

                # 导出 Excel
                from app_paths import get_output_dir
                out_dir = get_output_dir() / "年度汇算清缴"
                out_path = out_dir / f"年度汇算清缴底稿_{result.get('tax_year', 0)}年.xlsx"
                saved = export_excel(result, out_path)
                self.log(f"💾 Excel 底稿已保存: {saved}")
                self._on_annual_done(True, saved)
            except Exception as e:
                self._on_annual_error(e)

        threading.Thread(target=_task, daemon=True).start()

    def _on_annual_done(self, success: bool, path: str = ""):
        """年度汇算完成回调"""
        self._set_buttons_enabled(True)
        self.update_status("✅ 年度汇算清缴完成")
        self.log("✅ 年度汇算清缴计算完成！")
        if path:
            self.log(f"📁 底稿位置: {path}")

    def _on_annual_error(self, e: Exception):
        """年度汇算失败回调"""
        self._set_buttons_enabled(True)
        self.update_status("❌ 年度汇算清缴失败")
        self.log(f"❌ 年度汇算清缴失败: {e}")

    def create_action_area(self, parent):
        """创建操作按钮区域 - 优化布局"""
        action_frame = ttk.Frame(parent, style='Ultimate.TFrame')
        action_frame.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=(10, 0))

        ttk.Button(
            action_frame,
            text="🔄 重置",
            command=self.reset_selection,
            style='Ultimate.TButton'
        ).pack(side=tk.LEFT)

        ttk.Button(
            action_frame,
            text="📤 BIP导出",
            command=self.run_bip_export,
            style='Ultimate.TButton'
        ).pack(side=tk.LEFT, padx=(10, 0))

        ttk.Button(
            action_frame,
            text="🚀 执行全流程",
            command=self.run_full_workflow,
            style='Ultimate.Success.TButton'
        ).pack(side=tk.LEFT, padx=(10, 0))

        ttk.Button(
            action_frame,
            text="✅ 确认选择",
            command=self.confirm_selection,
            style='Ultimate.Success.TButton'
        ).pack(side=tk.RIGHT, padx=(15, 0))
        
        self.status_var = tk.StringVar(value="✨ 就绪，请选择数据源和税金底稿")
        status_frame = ttk.Frame(action_frame, style='Ultimate.TFrame')
        status_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(25, 0))
        
        status_icon = ttk.Label(status_frame, text="●", 
                               foreground=self.COLORS['primary'],
                               font=('Microsoft YaHei UI', 14, 'bold'))
        status_icon.pack(side=tk.LEFT, padx=(0, 10))
        
        status_label = ttk.Label(
            status_frame,
            textvariable=self.status_var,
            style='Ultimate.TLabel'
        )
        status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
    
    def create_log_area(self, parent):
        """创建日志区域 - 优化设计"""
        log_frame = ttk.LabelFrame(parent, text="  📋 操作日志  ", 
                                   style='Ultimate.TLabelframe', padding="20")
        log_frame.grid(row=4, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(25, 0))
        parent.rowconfigure(4, weight=1)
        
        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=10,
            wrap=tk.WORD,
            state='disabled',
            bg=self.COLORS['surface'],
            fg=self.COLORS['text_primary'],
            insertbackground=self.COLORS['primary'],
            font=('Consolas', 10),
            borderwidth=1,
            relief='solid',
            highlightthickness=0
        )
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
    
    def setup_keyboard_navigation(self):
        """设置键盘导航 - 提升可访问性"""
        self.root.bind('<Control-Tab>', self.cycle_tabs_forward)
        self.root.bind('<Control-Shift-Tab>', self.cycle_tabs_backward)
        self.root.bind('<Return>', self.handle_enter_key)
        self.root.bind('<Escape>', self.handle_escape_key)
    
    def cycle_tabs_forward(self, event):
        """向前切换标签 - Ctrl+Tab"""
        current = self.notebook.index(self.notebook.select())
        next_tab = (current + 1) % self.notebook.index('end')
        self.notebook.select(next_tab)
        return 'break'
    
    def cycle_tabs_backward(self, event):
        """向后切换标签 - Ctrl+Shift+Tab"""
        current = self.notebook.index(self.notebook.select())
        prev_tab = (current - 1) % self.notebook.index('end')
        self.notebook.select(prev_tab)
        return 'break'
    
    def handle_enter_key(self, event):
        """处理Enter键 - 快速确认（工作流执行中时忽略，防止重复触发P1-3）"""
        if self._running:
            return 'break'
        widget = self.root.focus_get()
        if isinstance(widget, ttk.Button):
            widget.invoke()
        else:
            self.confirm_selection()
        return 'break'
    
    def handle_escape_key(self, event):
        """处理Escape键 - 重置选择（工作流执行中时忽略，防止状态脱节P1-1修复）"""
        if self._running:
            return 'break'
        self.reset_selection()
        return 'break'
    
    def log(self, message):
        """添加日志消息 - 带时间戳，自动限制行数防止内存膨胀"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.config(state='normal')

        log_entry = f"[{timestamp}] {message}\n"
        self.log_text.insert(tk.END, log_entry)
        self.log_text.see(tk.END)

        # 限制日志行数（保留最近2000行，P2-6修复）
        line_count = int(self.log_text.index('end-1c').split('.')[0])
        if line_count > 2000:
            self.log_text.delete(1.0, f"{line_count - 2000}.0")

        self.log_text.config(state='disabled')
    
    def browse_directory(self):
        """浏览目录 - 优化体验"""
        directory = filedialog.askdirectory(
            title="选择表格目录",
            initialdir=str(Path.home())
        )
        if directory:
            self.dir_path_var.set(directory)
            self.selected_data_source = directory
            self.log(f"✅ 已选择目录: {Path(directory).name}")
            self.update_status(f"✅ 目录已选择: {Path(directory).name}")
    
    def add_files(self):
        """添加文件 - 优化体验"""
        files = filedialog.askopenfilenames(
            title="选择数据文件",
            initialdir=str(Path.home()),
            filetypes=[
                ("Excel文件", "*.xlsx *.xls"),
                ("CSV文件", "*.csv"),
                ("所有文件", "*.*")
            ]
        )
        added_count = 0
        for file_path in files:
            if file_path not in self.selected_data_files:
                self.selected_data_files.append(file_path)
                self.files_listbox.insert(tk.END, Path(file_path).name)
                self.log(f"✅ 已添加文件: {Path(file_path).name}")
                added_count += 1
        if added_count > 0:
            self.update_status(f"✅ 已添加 {added_count} 个文件")
    
    def remove_selected_files(self):
        """移除选中的文件"""
        selected_indices = self.files_listbox.curselection()
        removed_count = 0
        for index in reversed(selected_indices):
            file_path = self.selected_data_files[index]
            self.files_listbox.delete(index)
            self.selected_data_files.pop(index)
            self.log(f"➖ 已移除文件: {Path(file_path).name}")
            removed_count += 1
        if removed_count > 0:
            self.update_status(f"➖ 已移除 {removed_count} 个文件")
    
    def clear_files_list(self):
        """清空文件列表"""
        self.files_listbox.delete(0, tk.END)
        self.selected_data_files.clear()
        self.log("🗑️  已清空文件列表")
        self.update_status("🗑️  文件列表已清空")
    
    def browse_worksheet(self):
        """浏览税金底稿文件"""
        file_path = filedialog.askopenfilename(
            title="选择税金底稿模板",
            initialdir=str(Path.home()),
            filetypes=[
                ("Excel文件", "*.xlsx *.xls"),
                ("所有文件", "*.*")
            ]
        )
        if file_path:
            self.worksheet_path_var.set(file_path)
            self.selected_tax_worksheet = file_path
            self.log(f"✅ 已选择税金底稿: {Path(file_path).name}")
            self.update_status(f"✅ 税金底稿已选择: {Path(file_path).name}")
    
    def update_status(self, message):
        """更新状态"""
        self.status_var.set(message)
    
    def validate_selection(self):
        """验证选择"""
        if not self.dir_path_var.get() and not self.selected_data_files:
            messagebox.showwarning("⚠️  提示", "请选择数据源（目录或文件）")
            return False
        
        if not self.worksheet_path_var.get():
            messagebox.showwarning("⚠️  提示", "请选择税金底稿模板")
            return False
        
        worksheet_path = Path(self.worksheet_path_var.get())
        if not worksheet_path.exists():
            messagebox.showerror("❌ 错误", "税金底稿文件不存在")
            return False
        
        valid_extensions = ['.xlsx', '.xls']
        if worksheet_path.suffix.lower() not in valid_extensions:
            messagebox.showerror("❌ 错误", "税金底稿必须是Excel格式 (.xlsx, .xls)")
            return False
        
        return True
    
    def confirm_selection(self):
        """确认选择 - 优化体验"""
        if not self.validate_selection():
            return

        selection_data = {
            'timestamp': datetime.now().isoformat(),
            'data_source': {
                'directory': self.dir_path_var.get(),
                'files': self.selected_data_files
            },
            'tax_worksheet': self.worksheet_path_var.get()
        }

        self.save_selection(selection_data)
        self.selection_history.append(selection_data)

        self.log("="*65)
        self.log("🎉 选择确认成功！")
        self.log(f"📊 数据源目录: {selection_data['data_source']['directory'] or '未选择'}")
        self.log(f"📄 数据文件数: {len(selection_data['data_source']['files'])}")
        self.log(f"📝 税金底稿: {Path(selection_data['tax_worksheet']).name}")
        self.log("="*65)

        self.update_status("🎉 选择已确认，准备就绪！")

        messagebox.showinfo(
            "✅ 成功",
            "选择已确认！\n\n"
            f"📊 数据源目录: {selection_data['data_source']['directory'] or '未选择'}\n"
            f"📄 数据文件数: {len(selection_data['data_source']['files'])}\n"
            f"📝 税金底稿: {Path(selection_data['tax_worksheet']).name}\n\n"
            "系统已记录您的选择，准备进行后续处理。\n\n"
            "💡 提示:\n"
            "  • 点击「🚀 执行全流程」开始自动化处理\n"
            "  • 点击「📤 BIP导出」单独导出BIP数据\n"
            "  • 底稿文件将由系统自动发现，所选模板仅作记录"
        )

    def run_bip_export(self):
        """单独执行BIP数据导出 — 后台线程避免GUI卡死"""
        # BIP导出只需目录，不需要worksheet（P1-7修复）
        month_dir = self.dir_path_var.get().strip()
        if not month_dir or not Path(month_dir).is_dir():
            messagebox.showwarning("⚠️ 警告", "请先选择有效的数据源目录！")
            return

        self.log("="*65)
        self.log("📤 开始BIP数据导出...")
        self.log(f"📁 目标目录: {month_dir}")
        self.log("="*65)
        self.update_status("📤 正在导出BIP数据...")
        self._set_buttons_enabled(False)

        def _task():
            try:
                import sys
                from app_paths import app_dir; tools_dir = app_dir()
                if str(tools_dir) not in sys.path:
                    sys.path.insert(0, str(tools_dir))

                from main import TaxAutomationTool
                tool = TaxAutomationTool(month_dir)
                success = tool.run_bip_export()

                self.root.after(0, lambda: self._on_bip_done(success))
            except Exception as e:
                import traceback
                err = traceback.format_exc()
                self.root.after(0, lambda: self._on_bip_error(e, err))

        threading.Thread(target=_task, daemon=True).start()

    def _on_bip_done(self, success):
        self._set_buttons_enabled(True)
        if success:
            self.log("✅ BIP导出完成！")
            self.update_status("✅ BIP导出完成！")
        else:
            self.log("⚠️ BIP导出未完成（可能需手动干预）")
            self.update_status("⚠️ BIP导出未完成")

    def _on_bip_error(self, e, err):
        self._set_buttons_enabled(True)
        self.log(f"❌ BIP导出失败: {e}")
        self.log(err)
        self.update_status("❌ BIP导出失败")

    def run_full_workflow(self):
        """执行全流程自动化处理 — 后台线程避免GUI卡死"""
        if not self.validate_selection():
            return

        month_dir = self.dir_path_var.get().strip()
        if not month_dir or not Path(month_dir).is_dir():
            messagebox.showwarning("⚠️ 警告", "请先选择有效的数据源目录！")
            return

        self.log("="*65)
        self.log("🚀 开始执行全流程自动化处理...")
        self.log(f"📁 目标目录: {month_dir}")
        self.log("="*65)
        self.update_status("🚀 正在执行全流程...")
        self._set_buttons_enabled(False)

        def _task():
            try:
                import sys
                from app_paths import app_dir; tools_dir = app_dir()
                if str(tools_dir) not in sys.path:
                    sys.path.insert(0, str(tools_dir))

                from main import TaxAutomationTool
                tool = TaxAutomationTool(month_dir)
                result = tool.run_all()

                self.root.after(0, lambda: self._on_workflow_done(result, month_dir))
            except Exception as e:
                import traceback
                err = traceback.format_exc()
                self.root.after(0, lambda: self._on_workflow_error(e, err))

        threading.Thread(target=_task, daemon=True).start()

    def _on_workflow_done(self, result, month_dir):
        self._set_buttons_enabled(True)
        self.log("")
        self.log("="*65)
        if result and result.get('success'):
            self.log("✅ 全流程执行完成！")
        else:
            self.log("⚠️ 全流程部分失败，详情见日志")
        if result and result.get('tax_data'):
            td = result['tax_data']
            self.log(f"  增值税应纳税额: {td.get('增值税应纳税额', 0):,.2f}")
            self.log(f"  附加税合计: {td.get('附加税合计', 0):,.2f}")
        # R32新增: 数据校验结果展示到日志区（VAT/ADD/IT/REL规则）
        if result and result.get('validation') and result['validation'].get('summary'):
            v = result['validation']['summary']
            v_failed = v.get('失败', 0)
            v_high = v.get('高严重度失败', 0)
            self.log(f"  🔍 数据校验: 共{v.get('总规则数', 0)}条规则，"
                     f"通过{v.get('通过', 0)}/失败{v_failed}/跳过{v.get('跳过', 0)}")
            if v_failed > 0:
                self.log(f"  ⚠️ 校验未通过 {v_failed} 条（高严重度 {v_high} 条）"
                         "，请查看 生成的底稿/税金校验报告_*.xlsx 逐条复核")
            else:
                self.log("  ✅ 数据校验全部通过")
        if result and result.get('errors'):
            for err in result['errors']:
                self.log(f"  ⚠️ {err}")
        self.log("="*65)
        self.update_status("✅ 全流程执行完成！")
        messagebox.showinfo("✅ 完成",
            "全流程自动化处理完成！\n\n"
            f"📁 目录: {month_dir}\n"
            "📋 详细信息请查看日志区域")

    def _on_workflow_error(self, e, err):
        self._set_buttons_enabled(True)
        self.log(f"❌ 执行失败: {e}")
        self.log(err)
        self.update_status("❌ 执行失败，请查看日志")
        messagebox.showerror("❌ 错误", f"执行失败:\n{e}")

    def _set_buttons_enabled(self, enabled: bool):
        """启用/禁用所有操作按钮（防止重复点击）+ 设置运行标志"""
        self._running = not enabled  # 工作流执行中标志（P1-3修复）
        state = 'normal' if enabled else 'disabled'
        for widget in self.root.winfo_children():
            self._set_widgets_state_recursive(widget, state)

    def _set_widgets_state_recursive(self, widget, state):
        """递归设置按钮状态"""
        try:
            if isinstance(widget, ttk.Button):
                widget.configure(state=state)
            for child in widget.winfo_children():
                self._set_widgets_state_recursive(child, state)
        except Exception:
            pass
    
    def reset_selection(self):
        """重置选择 - 优化体验"""
        self.dir_path_var.set("")
        self.worksheet_path_var.set("")
        self.files_listbox.delete(0, tk.END)
        self.selected_data_files.clear()
        self.selected_data_source = None
        self.selected_tax_worksheet = None
        
        self.log("🔄 已重置所有选择")
        self.update_status("✨ 就绪，请选择数据源和税金底稿")
    
    def save_selection(self, selection_data):
        """保存选择（只存最新一条，用dict格式便于读取）"""
        try:
            from app_paths import app_dir; config_dir = app_dir()
            config_file = config_dir / "gui_selections.json"

            # 存为dict而非list，便于load时直接.get()读取
            with config_file.open('w', encoding='utf-8') as f:
                json.dump(selection_data, f, ensure_ascii=False, indent=2)

            self.log(f"💾 选择已保存到: {config_file.name}")

        except Exception as e:
            self.log(f"❌ 保存选择失败: {e}")
    
    def load_previous_selections(self):
        """加载之前的选择并回填输入框"""
        try:
            from app_paths import app_dir; config_dir = app_dir()
            config_file = config_dir / "gui_selections.json"

            if config_file.exists():
                with open(config_file, 'r', encoding='utf-8') as f:
                    history = json.load(f)

                if history:
                    # 回填数据源目录
                    data_source = history.get('data_source', {})
                    directory = data_source.get('directory', '')
                    if directory and Path(directory).is_dir():
                        self.dir_path_var.set(directory)
                        self.log(f"📋 已恢复数据源目录: {directory}")

                    # 回填税金底稿路径
                    tax_worksheet = history.get('tax_worksheet', '')
                    if tax_worksheet and Path(tax_worksheet).exists():
                        self.worksheet_path_var.set(tax_worksheet)
                        self.log(f"📋 已恢复税金底稿: {Path(tax_worksheet).name}")

        except Exception as e:
            self.log(f"⚠️ 加载上次选择失败: {e}")


def main():
    """主函数"""
    root = tk.Tk()
    app = UltimateTaxWorksheetGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
