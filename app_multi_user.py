"""
标书编写智能体 - 多用户版Flask应用
支持管理员和普通用户，双数据库架构
"""

import os
import uuid
import json
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, jsonify, session, send_file, redirect, url_for
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename
from bid_agent import BidAgent, BidStructure
from models import db, User, SystemConfig, BidTemplate, Bid, BidHistory
from dotenv import load_dotenv
import subprocess
import tempfile
from sqlalchemy import inspect, text

# 加载环境变量
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'your-secret-key-here-change-in-production')

# 数据库配置
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///bid_system.db'
app.config['SQLALCHEMY_BINDS'] = {
    'bids': 'sqlite:///bids.db'  # 第二个数据库用于存储标书数据
}
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# 文件上传配置
UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'outputs'
ALLOWED_EXTENSIONS = {'doc', 'docx', 'txt'}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# 初始化扩展
db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def admin_required(f):
    """管理员权限装饰器"""
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if not current_user.is_admin():
            return jsonify({'success': False, 'message': '需要管理员权限'}), 403
        return f(*args, **kwargs)
    return decorated_function


def allowed_file(filename):
    """检查文件类型是否允许"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def convert_doc_to_text(file_path):
    """将doc/docx文件转换为文本"""
    if file_path.endswith('.txt'):
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()

    try:
        temp_txt = tempfile.NamedTemporaryFile(mode='w+', suffix='.txt', delete=False, encoding='utf-8')
        temp_txt.close()

        subprocess.run([
            'textutil', '-convert', 'txt',
            file_path, '-output', temp_txt.name
        ], check=True)

        with open(temp_txt.name, 'r', encoding='utf-8') as f:
            content = f.read()

        os.unlink(temp_txt.name)
        return content
    except Exception as e:
        raise ValueError(f"文件转换失败: {str(e)}")


def _normalize_str_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        candidates = [value]
    elif isinstance(value, (set, tuple)):
        candidates = list(value)
    elif isinstance(value, list):
        candidates = value
    else:
        candidates = [value]
    normalized = []
    for item in candidates:
        if item is None:
            continue
        text = str(item).strip()
        if text:
            normalized.append(text)
    return normalized


def normalize_structure_dict(structure):
    """统一结构字段，兼容旧数据并补齐新字段"""
    if not structure:
        return {"chapters": []}

    chapters = structure.get('chapters')
    if not isinstance(chapters, list):
        chapters = []
        structure['chapters'] = chapters

    for chapter in chapters:
        if not isinstance(chapter, dict):
            continue
        if 'method' in chapter and not chapter.get('writing_guide'):
            chapter['writing_guide'] = chapter.get('method')
        chapter.pop('method', None)
        chapter['writing_guide'] = str(chapter.get('writing_guide', '') or '').strip()

        if not chapter.get('required_info') and chapter.get('requirements'):
            chapter['required_info'] = chapter.get('requirements')
        chapter.pop('requirements', None)
        chapter['required_info'] = _normalize_str_list(chapter.get('required_info'))
        chapter['writing_examples'] = _normalize_str_list(chapter.get('writing_examples'))
        chapter['required_forms'] = _normalize_str_list(chapter.get('required_forms'))
        chapter['placeholder_fields'] = _normalize_str_list(chapter.get('placeholder_fields'))
        chapter['narrative_requirements'] = _normalize_str_list(chapter.get('narrative_requirements'))

        requires_content_raw = chapter.get('requires_content', True)
        if isinstance(requires_content_raw, str):
            requires_content = requires_content_raw.strip().lower() not in ('false', '0', 'no', 'n', '否')
        else:
            requires_content = bool(requires_content_raw)
        chapter['requires_content'] = requires_content

        reason = chapter.get('non_fill_reason') or chapter.get('nonFillReason')
        reason = str(reason).strip() if reason is not None else None
        if not requires_content and not reason:
            reason = "模板说明该部分无需填写。"
        chapter['non_fill_reason'] = reason

        # 附件提醒自动加入信息要点
        if chapter['required_forms']:
            attachment_hint = f"准备并上传：{'、'.join(chapter['required_forms'])}"
            has_attachment_info = any(('附件' in info) or ('上传' in info) for info in chapter['required_info'])
            if not has_attachment_info:
                if attachment_hint not in chapter['required_info']:
                    chapter['required_info'].append(attachment_hint)

        # 去重保持顺序
        def _dedupe_list(items):
            seen = set()
            result = []
            for item in items:
                if item not in seen:
                    seen.add(item)
                    result.append(item)
            return result

        chapter['required_info'] = _dedupe_list(chapter['required_info'])
        chapter['writing_examples'] = _dedupe_list(chapter['writing_examples'])
        chapter['required_forms'] = _dedupe_list(chapter['required_forms'])
        chapter['placeholder_fields'] = _dedupe_list(chapter['placeholder_fields'])
        chapter['narrative_requirements'] = _dedupe_list(chapter['narrative_requirements'])

    return structure


def get_agent():
    """获取AI Agent实例（使用系统配置）"""
    api_key = SystemConfig.query.filter_by(key='api_key').first()
    base_url = SystemConfig.query.filter_by(key='api_base_url').first()
    model = SystemConfig.query.filter_by(key='model').first()

    if not api_key:
        raise ValueError("系统未配置API密钥，请联系管理员")

    return BidAgent(
        api_key=api_key.value,
        base_url=base_url.value if base_url else None,
        model=model.value if model else 'deepseek-chat'
    )


# ==================== 公共路由 ====================

@app.route('/')
def index():
    """首页 - 根据登录状态跳转"""
    if current_user.is_authenticated:
        if current_user.is_admin():
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('user_dashboard'))
    return redirect(url_for('login'))


@app.route('/login')
def login():
    """登录页面"""
    return render_template('login.html')


@app.route('/api/login', methods=['POST'])
def api_login():
    """登录API"""
    data = request.json
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'success': False, 'message': '用户名和密码不能为空'})

    user = User.query.filter_by(username=username).first()

    if not user or not user.check_password(password):
        return jsonify({'success': False, 'message': '用户名或密码错误'})

    if not user.is_active:
        return jsonify({'success': False, 'message': '账号已被禁用'})

    login_user(user)
    user.last_login = datetime.utcnow()
    db.session.commit()

    return jsonify({
        'success': True,
        'message': '登录成功',
        'user': user.to_dict()
    })


@app.route('/api/logout', methods=['POST'])
@login_required
def api_logout():
    """登出API"""
    logout_user()
    return jsonify({'success': True, 'message': '已登出'})


# ==================== 管理员路由 ====================

@app.route('/admin')
@admin_required
def admin_dashboard():
    """管理员仪表板"""
    return render_template('admin_dashboard.html')


@app.route('/api/admin/users', methods=['GET'])
@admin_required
def admin_get_users():
    """获取所有用户"""
    users = User.query.all()
    return jsonify({
        'success': True,
        'users': [u.to_dict() for u in users]
    })


@app.route('/api/admin/users', methods=['POST'])
@admin_required
def admin_create_user():
    """创建用户"""
    data = request.json
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')
    role = data.get('role', 'user')

    if not all([username, email, password]):
        return jsonify({'success': False, 'message': '缺少必要字段'})

    if User.query.filter_by(username=username).first():
        return jsonify({'success': False, 'message': '用户名已存在'})

    if User.query.filter_by(email=email).first():
        return jsonify({'success': False, 'message': '邮箱已存在'})

    user = User(username=username, email=email, role=role)
    user.set_password(password)

    db.session.add(user)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': '用户创建成功',
        'user': user.to_dict()
    })


@app.route('/api/admin/users/<int:user_id>', methods=['PUT'])
@admin_required
def admin_update_user(user_id):
    """更新用户"""
    user = User.query.get_or_404(user_id)
    data = request.json

    if 'email' in data:
        user.email = data['email']
    if 'role' in data:
        user.role = data['role']
    if 'is_active' in data:
        user.is_active = data['is_active']
    if 'password' in data and data['password']:
        user.set_password(data['password'])

    db.session.commit()

    return jsonify({
        'success': True,
        'message': '用户更新成功',
        'user': user.to_dict()
    })


@app.route('/api/admin/users/<int:user_id>', methods=['DELETE'])
@admin_required
def admin_delete_user(user_id):
    """删除用户"""
    user = User.query.get_or_404(user_id)

    if user.is_admin() and User.query.filter_by(role='admin').count() == 1:
        return jsonify({'success': False, 'message': '不能删除最后一个管理员'})

    db.session.delete(user)
    db.session.commit()

    return jsonify({'success': True, 'message': '用户已删除'})


@app.route('/api/admin/config', methods=['GET'])
@admin_required
def admin_get_config():
    """获取系统配置"""
    configs = SystemConfig.query.all()
    return jsonify({
        'success': True,
        'configs': {c.key: c.value for c in configs}
    })


@app.route('/api/admin/config', methods=['POST'])
@admin_required
def admin_update_config():
    """更新系统配置"""
    data = request.json

    for key, value in data.items():
        config = SystemConfig.query.filter_by(key=key).first()
        if config:
            config.value = value
            config.updated_by = current_user.id
        else:
            config = SystemConfig(key=key, value=value, updated_by=current_user.id)
            db.session.add(config)

    db.session.commit()

    return jsonify({'success': True, 'message': '配置更新成功'})


@app.route('/api/admin/templates', methods=['GET'])
@admin_required
def admin_get_templates():
    """获取所有模板"""
    templates = BidTemplate.query.all()
    return jsonify({
        'success': True,
        'templates': [t.to_dict() for t in templates]
    })


@app.route('/api/admin/templates/upload', methods=['POST'])
@admin_required
def admin_upload_template():
    """上传标书模板"""
    if 'file' not in request.files:
        return jsonify({'success': False, 'message': '没有文件上传'})

    file = request.files['file']
    name = request.form.get('name', file.filename)
    description = request.form.get('description', '')
    is_default = request.form.get('is_default', 'false') == 'true'

    if not allowed_file(file.filename):
        return jsonify({'success': False, 'message': '不支持的文件类型'})

    try:
        # 保存文件
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], f"template_{datetime.now().timestamp()}_{filename}")
        file.save(filepath)

        # 转换为文本
        content = convert_doc_to_text(filepath)

        # 分析模板结构
        agent = get_agent()
        structure = agent.analyze_template(content)
        structure_dict = normalize_structure_dict(structure.model_dump())

        # 如果设为默认，取消其他默认模板
        if is_default:
            BidTemplate.query.filter_by(is_default=True).update({'is_default': False})

        # 保存模板
        template = BidTemplate(
            name=name,
            description=description,
            content=content,
            structure=structure_dict,
            is_default=is_default,
            created_by=current_user.id
        )

        db.session.add(template)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': '模板上传成功',
            'template': template.to_dict()
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'上传失败: {str(e)}'})


@app.route('/api/admin/templates/<int:template_id>', methods=['PUT'])
@admin_required
def admin_update_template(template_id):
    """更新模板"""
    template = BidTemplate.query.get_or_404(template_id)
    data = request.json

    if 'name' in data:
        template.name = data['name']
    if 'description' in data:
        template.description = data['description']
    if 'is_default' in data:
        if data['is_default']:
            BidTemplate.query.filter_by(is_default=True).update({'is_default': False})
        template.is_default = data['is_default']

    db.session.commit()

    return jsonify({
        'success': True,
        'message': '模板更新成功',
        'template': template.to_dict()
    })


@app.route('/api/admin/templates/<int:template_id>', methods=['DELETE'])
@admin_required
def admin_delete_template(template_id):
    """删除模板"""
    template = BidTemplate.query.get_or_404(template_id)

    if template.is_default:
        return jsonify({'success': False, 'message': '不能删除默认模板'})

    db.session.delete(template)
    db.session.commit()

    return jsonify({'success': True, 'message': '模板已删除'})


# ==================== 用户路由 ====================

@app.route('/user')
@login_required
def user_dashboard():
    """用户仪表板"""
    return render_template('user_dashboard.html')


@app.route('/user/bid/new')
@login_required
def user_new_bid():
    """创建新标书页面"""
    return render_template('bid_editor.html')


@app.route('/user/bid/<int:bid_id>')
@login_required
def user_edit_bid(bid_id):
    """编辑标书页面"""
    bid = Bid.query.get_or_404(bid_id)

    if bid.user_id != current_user.id:
        return "无权访问", 403

    # 如果结构未确认，跳转到结构确认页面
    if not bid.structure_confirmed:
        return render_template('structure_review.html', bid_id=bid_id)

    return render_template('bid_editor.html', bid_id=bid_id)


@app.route('/api/user/bids', methods=['GET'])
@login_required
def user_get_bids():
    """获取用户的所有标书"""
    bids = Bid.query.filter_by(user_id=current_user.id).order_by(Bid.updated_at.desc()).all()
    return jsonify({
        'success': True,
        'bids': [b.to_dict() for b in bids]
    })


@app.route('/api/user/bids', methods=['POST'])
@login_required
def user_create_bid():
    """创建新标书 - 第一步：上传模板文件"""
    if 'file' not in request.files:
        return jsonify({'success': False, 'message': '请上传模板文件'})

    file = request.files['file']
    title = request.form.get('title')
    description = request.form.get('description', '')

    if not title:
        return jsonify({'success': False, 'message': '标书标题不能为空'})

    if not allowed_file(file.filename):
        return jsonify({'success': False, 'message': '不支持的文件类型，请上传 .doc, .docx 或 .txt 文件'})

    try:
        # 保存上传的文件
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], f"bid_{datetime.now().timestamp()}_{filename}")
        file.save(filepath)

        # 转换为文本
        content = convert_doc_to_text(filepath)

        # 使用 AI 分析模板结构
        agent = get_agent()
        structure = agent.analyze_template(content)
        structure_dict = normalize_structure_dict(structure.model_dump())

        # 创建标书（状态为 structure_review）
        bid = Bid(
            user_id=current_user.id,
            title=title,
            description=description,
            status='structure_review',  # 等待用户确认结构
            structure=structure_dict,
            structure_confirmed=False,
            template_file=filepath,
            content={}
        )

        db.session.add(bid)
        db.session.commit()

        # 记录历史
        history = BidHistory(
            bid_id=bid.id,
            action='create'
        )
        db.session.add(history)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': '模板分析完成，请确认章节结构',
            'bid': bid.to_dict()
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'创建失败: {str(e)}'})


@app.route('/api/user/bids/<int:bid_id>', methods=['GET'])
@login_required
def user_get_bid(bid_id):
    """获取标书详情"""
    bid = Bid.query.get_or_404(bid_id)

    if bid.user_id != current_user.id:
        return jsonify({'success': False, 'message': '无权访问'}), 403

    structure_dict = normalize_structure_dict(dict(bid.structure) if bid.structure else {'chapters': []})
    bid_dict = bid.to_dict()
    bid_dict['structure'] = structure_dict

    return jsonify({
        'success': True,
        'bid': bid_dict,
        'structure': structure_dict,
        'content': bid.content
    })


@app.route('/api/user/bids/<int:bid_id>/structure', methods=['PUT'])
@login_required
def user_update_structure(bid_id):
    """用户修改并确认标书结构"""
    bid = Bid.query.get_or_404(bid_id)

    if bid.user_id != current_user.id:
        return jsonify({'success': False, 'message': '无权操作'}), 403

    data = request.json
    new_structure = data.get('structure')
    confirm = data.get('confirm', False)

    if not new_structure:
        return jsonify({'success': False, 'message': '结构数据不能为空'})

    try:
        normalized_structure = normalize_structure_dict(new_structure)

        # 更新结构
        bid.structure = normalized_structure

        # 如果用户确认了结构，更新状态
        if confirm:
            bid.structure_confirmed = True
            bid.status = 'writing'  # 进入编写阶段

            # 初始化内容字典
            bid.content = {}
            for i, chap in enumerate(normalized_structure.get('chapters', [])):
                if chap.get('requires_content', True):
                    bid.content[str(i)] = ''
                else:
                    bid.content[str(i)] = chap.get('non_fill_reason') or '模板说明该部分无需填写。'

        db.session.commit()

        # 记录历史
        history = BidHistory(
            bid_id=bid.id,
            action='structure_update' if not confirm else 'structure_confirmed'
        )
        db.session.add(history)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': '结构已更新' if not confirm else '结构已确认，可以开始编写',
            'bid': bid.to_dict()
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'更新失败: {str(e)}'})


@app.route('/api/user/bids/<int:bid_id>/chapter/<int:chapter_index>/write', methods=['POST'])
@login_required
def user_write_chapter(bid_id, chapter_index):
    """编写章节"""
    bid = Bid.query.get_or_404(bid_id)

    if bid.user_id != current_user.id:
        return jsonify({'success': False, 'message': '无权操作'}), 403

    # 检查结构是否已确认
    if not bid.structure_confirmed:
        return jsonify({'success': False, 'message': '请先确认标书结构'}), 400

    data = request.json
    user_input = data.get('user_input', '')

    try:
        # 使用AI生成内容
        if not bid.structure:
            return jsonify({'success': False, 'message': '标书结构缺失，请重新上传模板'}), 400

        structure_dict = normalize_structure_dict(bid.structure or {'chapters': []})

        agent = get_agent()
        agent.structure = BidStructure(**structure_dict)

        content = agent.write_chapter(chapter_index, user_input)

        # 更新标书
        if bid.content is None:
            bid.content = {}
        bid.content[str(chapter_index)] = content
        bid.current_chapter = chapter_index
        bid.status = 'writing'
        bid.structure = structure_dict

        db.session.commit()

        # 记录历史
        history = BidHistory(
            bid_id=bid.id,
            chapter_index=chapter_index,
            action='write',
            content_after=content
        )
        db.session.add(history)
        db.session.commit()

        return jsonify({
            'success': True,
            'content': content
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'生成失败: {str(e)}'})


@app.route('/api/user/bids/<int:bid_id>/chapter/<int:chapter_index>/revise', methods=['POST'])
@login_required
def user_revise_chapter(bid_id, chapter_index):
    """修改章节"""
    bid = Bid.query.get_or_404(bid_id)

    if bid.user_id != current_user.id:
        return jsonify({'success': False, 'message': '无权操作'}), 403

    data = request.json
    revision_request = data.get('revision_request', '')

    try:
        if not bid.structure:
            return jsonify({'success': False, 'message': '标书结构缺失，请重新上传模板'}), 400

        structure_dict = normalize_structure_dict(bid.structure or {'chapters': []})

        agent = get_agent()
        agent.structure = BidStructure(**structure_dict)

        # 恢复当前内容
        if bid.content and str(chapter_index) in bid.content:
            agent.structure.chapters[chapter_index].content = bid.content[str(chapter_index)]

        if bid.content is None:
            bid.content = {}

        content_before = bid.content.get(str(chapter_index), '')
        content = agent.revise_chapter(chapter_index, revision_request)

        # 更新标书
        bid.content[str(chapter_index)] = content
        bid.structure = structure_dict
        db.session.commit()

        # 记录历史
        history = BidHistory(
            bid_id=bid.id,
            chapter_index=chapter_index,
            action='revise',
            content_before=content_before,
            content_after=content
        )
        db.session.add(history)
        db.session.commit()

        return jsonify({
            'success': True,
            'content': content
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'修改失败: {str(e)}'})


@app.route('/api/user/bids/<int:bid_id>/export', methods=['POST'])
@login_required
def user_export_bid(bid_id):
    """导出标书为Word"""
    bid = Bid.query.get_or_404(bid_id)

    if bid.user_id != current_user.id:
        return jsonify({'success': False, 'message': '无权操作'}), 403

    try:
        if not bid.structure:
            return jsonify({'success': False, 'message': '标书结构缺失，请重新上传模板'}), 400

        structure_dict = normalize_structure_dict(bid.structure or {'chapters': []})

        agent = get_agent()
        agent.structure = BidStructure(**structure_dict)

        # 恢复内容
        if bid.content:
            for chapter_idx, content in bid.content.items():
                agent.structure.chapters[int(chapter_idx)].content = content

        # 导出
        output_filename = f"bid_{bid.id}_{datetime.now().timestamp()}.docx"
        output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_filename)

        agent.export_to_word(output_path)

        # 更新状态
        bid.status = 'completed'
        bid.completed_at = datetime.utcnow()
        bid.structure = structure_dict
        db.session.commit()

        # 记录历史
        history = BidHistory(
            bid_id=bid.id,
            action='export'
        )
        db.session.add(history)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': '导出成功',
            'filename': output_filename
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'导出失败: {str(e)}'})


@app.route('/api/user/bids/<int:bid_id>/delete', methods=['DELETE'])
@login_required
def user_delete_bid(bid_id):
    """删除标书"""
    bid = Bid.query.get_or_404(bid_id)

    if bid.user_id != current_user.id:
        return jsonify({'success': False, 'message': '无权操作'}), 403

    db.session.delete(bid)
    db.session.commit()

    return jsonify({'success': True, 'message': '标书已删除'})


@app.route('/api/download/<filename>')
@login_required
def download_file(filename):
    """下载文件"""
    try:
        filepath = os.path.join(app.config['OUTPUT_FOLDER'], filename)
        return send_file(filepath, as_attachment=True, download_name='投标文件.docx')
    except Exception as e:
        return jsonify({'success': False, 'message': f'下载失败: {str(e)}'})


# ==================== 初始化 ====================

def ensure_schema():
    """在已激活的应用上下文中确保数据库结构完整"""
    db.create_all()

    inspector = inspect(db.engine)
    if 'bids' in inspector.get_table_names():
        columns = {col['name'] for col in inspector.get_columns('bids')}
        alter_statements = []
        if 'structure' not in columns:
            alter_statements.append("ALTER TABLE bids ADD COLUMN structure JSON")
        if 'structure_confirmed' not in columns:
            alter_statements.append("ALTER TABLE bids ADD COLUMN structure_confirmed BOOLEAN DEFAULT 0")
        if 'template_file' not in columns:
            alter_statements.append("ALTER TABLE bids ADD COLUMN template_file VARCHAR(500)")
        if 'content' not in columns:
            alter_statements.append("ALTER TABLE bids ADD COLUMN content JSON")
        if 'current_chapter' not in columns:
            alter_statements.append("ALTER TABLE bids ADD COLUMN current_chapter INTEGER DEFAULT 0")
        if 'completed_at' not in columns:
            alter_statements.append("ALTER TABLE bids ADD COLUMN completed_at DATETIME")

        for statement in alter_statements:
            db.session.execute(text(statement))
        if alter_statements:
            db.session.commit()

    if not User.query.filter_by(username='admin').first():
        admin = User(
            username='admin',
            email='admin@example.com',
            role='admin'
        )
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print("默认管理员已创建: admin / admin123")


with app.app_context():
    ensure_schema()


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)
