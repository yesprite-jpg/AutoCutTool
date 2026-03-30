import sys
import os

print("🛡️ 启动精准级别防御：封杀母体污染源与废弃环境，捍卫无菌舱...")

# 1. 获取纯净无菌舱的绝对路径
clean_site_packages = os.path.abspath(os.path.join('.venv_clean', 'Lib', 'site-packages'))
clean_scripts = os.path.abspath(os.path.join('.venv_clean', 'Scripts'))

# 2. 强行置顶无菌舱，夺取导入最高优先级
sys.path.insert(0, clean_scripts)
sys.path.insert(0, clean_site_packages)

# 3. 【核心修正】极其精准的清洗逻辑：
def is_dirty_path(p):
    p_lower = p.lower()
    if '2eaglepy310' in p_lower and 'site-packages' in p_lower:
        return True
    if '.venv' in p_lower and '.venv_clean' not in p_lower:
        return True
    return False

# 执行 sys.path 清洗
sys.path = [p for p in sys.path if not is_dirty_path(p)]

# 4. 同理，极其精准地清洗环境变量 PYTHONPATH
if 'PYTHONPATH' in os.environ:
    paths = os.environ['PYTHONPATH'].split(os.pathsep)
    clean_paths = [p for p in paths if not is_dirty_path(p)]
    os.environ['PYTHONPATH'] = os.pathsep.join(clean_paths)

import PyInstaller.__main__

sys.setrecursionlimit(5000)
print("🚀 路径精准清洗完毕！开启纯净无菌打包...")

# 5. 执行 PyInstaller 打包任务
PyInstaller.__main__.run([
    'src/banben1.py',
    '-D',
    '--noconfirm',
    '-p', clean_site_packages,  
    '--collect-all=cv2',
    '--collect-all=tensorflow',
    '--collect-all=keras',
    '--collect-all=google',
    '--hidden-import=qdarktheme',
    '--hidden-import=scenedetect',
    '--hidden-import=tensorflow',
    # --- 将刚才裸跑查出的底层组件加入白名单强制打包 ---
    '--hidden-import=absl',
    '--hidden-import=ml_dtypes',
    '--hidden-import=opt_einsum',
    '--hidden-import=grpc',
    '--hidden-import=termcolor',
    '--hidden-import=six',
    '--hidden-import=typing_extensions',
    '--hidden-import=scipy',
    # ------------------------------------------------
    '--exclude-module=matplotlib',
    '--exclude-module=tkinter',
    '--exclude-module=PyQt5',
    '--exclude-module=PyQt6'
])