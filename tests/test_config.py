# tests/test_config.py

import time

import yaml

from smartbrief.config import ConfigManager

# Pytest Fixture `tmp_path` 会自动提供一个临时目录对象

def test_config_loading_and_get(tmp_path):
    """
    测试 ConfigManager 是否能正确加载配置文件，并通过 get() 方法获取值。
    """
    # 1. 准备：在临时目录中创建一个假的配置文件
    config_content = {
        'app_name': 'Uncocoon-Test',
        'version': '1.0',
        'database': {
            'host': 'localhost',
            'port': 5432
        }
    }
    config_file = tmp_path / "config.yaml"
    with open(config_file, 'w', encoding='utf-8') as f:
        yaml.dump(config_content, f)

    # 2. 执行：实例化 ConfigManager，指向我们的临时配置文件
    config_manager = ConfigManager(path=str(config_file))

    # 3. 验证：检查配置是否被正确加载
    assert config_manager.get('app_name') == 'Uncocoon-Test'
    assert config_manager.get('version') == '1.0'
    assert config_manager.get('database')['host'] == 'localhost'
    assert config_manager.get('non_existent_key') is None
    assert config_manager.get('non_existent_key', 'default_value') == 'default_value'

def test_config_reload_if_changed(tmp_path):
    """
    测试 ConfigManager 的热重载功能是否正常工作。
    """
    # 1. 准备：创建初始版本的配置文件
    config_content_v1 = {'status': 'initial'}
    config_file = tmp_path / "config.yaml"
    with open(config_file, 'w', encoding='utf-8') as f:
        yaml.dump(config_content_v1, f)

    # 2. 执行与验证 (阶段一): 加载初始配置
    config_manager = ConfigManager(path=str(config_file))
    assert config_manager.get('status') == 'initial'

    # 确保文件有不同的修改时间
    time.sleep(0.1)

    # 3. 准备 (阶段二): 修改配置文件，模拟外部变更
    config_content_v2 = {'status': 'updated'}
    with open(config_file, 'w', encoding='utf-8') as f:
        yaml.dump(config_content_v2, f)

    # 4. 执行与验证 (阶段二): 调用重载方法并检查结果
    reloaded = config_manager.reload_if_changed()
    assert reloaded is True  # 确认方法返回了True，表示发生了重载
    assert config_manager.get('status') == 'updated' # 确认配置已更新

    # 5. 执行与验证 (阶段三): 再次调用重载，不应该发生任何事
    not_reloaded = config_manager.reload_if_changed()
    assert not_reloaded is False # 确认方法返回了False
