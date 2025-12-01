import warnings

# 忽略 jieba 引入 pkg_resources 的弃用警告，避免运行时噪声
warnings.filterwarnings(
    "ignore",
    message="pkg_resources is deprecated as an API",
    category=UserWarning,
    module="jieba._compat",
)
