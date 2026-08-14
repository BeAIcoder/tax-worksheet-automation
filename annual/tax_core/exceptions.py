# -*- coding: utf-8 -*-
"""
自定义异常模块
定义税务计算相关的自定义异常类
"""

from typing import Optional, Any


class TaxCalculationError(Exception):
    """税金计算基础异常"""
    
    def __init__(self, message: str, details: Optional[dict] = None):
        """
        初始化税金计算异常
        
        Args:
            message: 错误消息
            details: 详细错误信息
        """
        self.message = message
        self.details = details or {}
        super().__init__(self.message)
    
    def __str__(self) -> str:
        if self.details:
            detail_str = ', '.join(f"{k}={v}" for k, v in self.details.items())
            return f"{self.message} ({detail_str})"
        return self.message


class ConfigurationError(TaxCalculationError):
    """配置错误异常"""
    
    def __init__(self, message: str, config_key: Optional[str] = None, config_value: Optional[Any] = None):
        """
        初始化配置异常
        
        Args:
            message: 错误消息
            config_key: 配置键名
            config_value: 错误的配置值
        """
        details = {}
        if config_key:
            details['config_key'] = config_key
        if config_value is not None:
            details['config_value'] = config_value
        super().__init__(message, details)


class ValidationError(TaxCalculationError):
    """数据验证异常"""
    
    def __init__(self, message: str, field_name: Optional[str] = None, field_value: Optional[Any] = None):
        """
        初始化验证异常
        
        Args:
            message: 错误消息
            field_name: 字段名
            field_value: 错误的字段值
        """
        details = {}
        if field_name:
            details['field_name'] = field_name
        if field_value is not None:
            details['field_value'] = field_value
        super().__init__(message, details)


class FileOperationError(TaxCalculationError):
    """文件操作异常"""
    
    def __init__(self, message: str, file_path: Optional[str] = None, operation: Optional[str] = None):
        """
        初始化文件操作异常
        
        Args:
            message: 错误消息
            file_path: 文件路径
            operation: 操作类型
        """
        details = {}
        if file_path:
            details['file_path'] = file_path
        if operation:
            details['operation'] = operation
        super().__init__(message, details)


class ExcelOperationError(FileOperationError):
    """Excel操作异常"""
    
    def __init__(self, message: str, file_path: Optional[str] = None, sheet_name: Optional[str] = None, cell_address: Optional[str] = None):
        """
        初始化Excel操作异常
        
        Args:
            message: 错误消息
            file_path: 文件路径
            sheet_name: 工作表名称
            cell_address: 单元格地址
        """
        details = {}
        if sheet_name:
            details['sheet_name'] = sheet_name
        if cell_address:
            details['cell_address'] = cell_address
        super().__init__(message, file_path, 'excel_operation')
        self.details.update(details)
