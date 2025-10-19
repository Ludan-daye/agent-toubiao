// 管理员控制台 JavaScript

let currentTab = 'dashboard';

// 切换标签页
function switchTab(tabName) {
    // 隐藏所有内容
    document.querySelectorAll('.tab-content').forEach(content => {
        content.classList.remove('active');
    });
    document.querySelectorAll('.tab').forEach(tab => {
        tab.classList.remove('active');
    });

    // 显示选中的内容
    document.getElementById(tabName).classList.add('active');
    event.target.classList.add('active');

    currentTab = tabName;

    // 加载数据
    if (tabName === 'users') {
        loadUsers();
    } else if (tabName === 'config') {
        loadConfig();
    } else if (tabName === 'templates') {
        loadTemplates();
    } else if (tabName === 'dashboard') {
        loadDashboard();
    }
}

// 加载仪表板
async function loadDashboard() {
    try {
        const [usersRes, templatesRes] = await Promise.all([
            fetch('/api/admin/users'),
            fetch('/api/admin/templates')
        ]);

        const usersData = await usersRes.json();
        const templatesData = await templatesRes.json();

        document.getElementById('stat-users').textContent = usersData.users?.length || 0;
        document.getElementById('stat-templates').textContent = templatesData.templates?.length || 0;
    } catch (error) {
        console.error('加载仪表板失败:', error);
    }
}

// 加载用户列表
async function loadUsers() {
    try {
        const response = await fetch('/api/admin/users');
        const data = await response.json();

        if (data.success) {
            renderUsers(data.users);
        }
    } catch (error) {
        console.error('加载用户失败:', error);
    }
}

// 渲染用户列表
function renderUsers(users) {
    const tbody = document.querySelector('#users-table tbody');
    tbody.innerHTML = '';

    users.forEach(user => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td>${user.username}</td>
            <td>${user.email}</td>
            <td><span class="badge badge-${user.role}">${user.role === 'admin' ? '管理员' : '普通用户'}</span></td>
            <td><span class="badge badge-${user.is_active ? 'active' : 'inactive'}">${user.is_active ? '正常' : '禁用'}</span></td>
            <td>${new Date(user.created_at).toLocaleDateString()}</td>
            <td>
                <button class="btn btn-primary btn-small" onclick="editUser(${user.id})">编辑</button>
                ${user.role !== 'admin' ? `<button class="btn btn-danger btn-small" onclick="deleteUser(${user.id})">删除</button>` : ''}
            </td>
        `;
        tbody.appendChild(tr);
    });
}

// 显示创建用户模态框
function showCreateUser() {
    document.getElementById('modal-create-user').classList.add('show');
}

// 创建用户
async function createUser(e) {
    e.preventDefault();

    const username = document.getElementById('new-username').value;
    const email = document.getElementById('new-email').value;
    const password = document.getElementById('new-password').value;
    const role = document.getElementById('new-role').value;

    try {
        const response = await fetch('/api/admin/users', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, email, password, role })
        });

        const data = await response.json();

        if (data.success) {
            alert('用户创建成功！');
            closeModal('modal-create-user');
            loadUsers();

            // 清空表单
            document.getElementById('new-username').value = '';
            document.getElementById('new-email').value = '';
            document.getElementById('new-password').value = '';
        } else {
            alert('创建失败: ' + data.message);
        }
    } catch (error) {
        alert('创建失败: ' + error.message);
    }

    return false;
}

// 删除用户
async function deleteUser(userId) {
    if (!confirm('确定要删除此用户吗？此操作不可恢复！')) {
        return;
    }

    try {
        const response = await fetch(`/api/admin/users/${userId}`, {
            method: 'DELETE'
        });

        const data = await response.json();

        if (data.success) {
            alert('用户已删除');
            loadUsers();
        } else {
            alert('删除失败: ' + data.message);
        }
    } catch (error) {
        alert('删除失败: ' + error.message);
    }
}

// 加载系统配置
async function loadConfig() {
    try {
        const response = await fetch('/api/admin/config');
        const data = await response.json();

        if (data.success) {
            document.getElementById('api_key').value = data.configs.api_key || '';
            document.getElementById('api_base_url').value = data.configs.api_base_url || '';
            document.getElementById('model').value = data.configs.model || 'deepseek-chat';
        }
    } catch (error) {
        console.error('加载配置失败:', error);
    }
}

// 保存系统配置
async function saveConfig(e) {
    e.preventDefault();

    const config = {
        api_key: document.getElementById('api_key').value,
        api_base_url: document.getElementById('api_base_url').value,
        model: document.getElementById('model').value
    };

    try {
        const response = await fetch('/api/admin/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(config)
        });

        const data = await response.json();

        const alertDiv = document.getElementById('config-alert');
        if (data.success) {
            alertDiv.innerHTML = '<div class="alert alert-success">配置保存成功！</div>';
        } else {
            alertDiv.innerHTML = `<div class="alert alert-error">保存失败: ${data.message}</div>`;
        }

        setTimeout(() => {
            alertDiv.innerHTML = '';
        }, 3000);
    } catch (error) {
        alert('保存失败: ' + error.message);
    }

    return false;
}

// 加载模板列表
async function loadTemplates() {
    try {
        const response = await fetch('/api/admin/templates');
        const data = await response.json();

        if (data.success) {
            renderTemplates(data.templates);
        }
    } catch (error) {
        console.error('加载模板失败:', error);
    }
}

// 渲染模板列表
function renderTemplates(templates) {
    const tbody = document.querySelector('#templates-table tbody');
    tbody.innerHTML = '';

    if (templates.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;color:#999;">暂无模板，请上传</td></tr>';
        return;
    }

    templates.forEach(template => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td>${template.name}</td>
            <td>${template.description || '-'}</td>
            <td>${template.is_default ? '<span class="badge badge-active">是</span>' : '<span class="badge">否</span>'}</td>
            <td>${new Date(template.created_at).toLocaleDateString()}</td>
            <td>
                <button class="btn btn-primary btn-small" onclick="setDefaultTemplate(${template.id})">设为默认</button>
                ${!template.is_default ? `<button class="btn btn-danger btn-small" onclick="deleteTemplate(${template.id})">删除</button>` : ''}
            </td>
        `;
        tbody.appendChild(tr);
    });
}

// 显示上传模板模态框
function showUploadTemplate() {
    document.getElementById('modal-upload-template').classList.add('show');
}

// 上传模板
async function uploadTemplate(e) {
    e.preventDefault();

    const name = document.getElementById('template-name').value;
    const description = document.getElementById('template-description').value;
    const file = document.getElementById('template-file').files[0];
    const isDefault = document.getElementById('template-default').checked;

    if (!file) {
        alert('请选择文件');
        return false;
    }

    const formData = new FormData();
    formData.append('file', file);
    formData.append('name', name);
    formData.append('description', description);
    formData.append('is_default', isDefault);

    try {
        const response = await fetch('/api/admin/templates/upload', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (data.success) {
            alert('模板上传成功！');
            closeModal('modal-upload-template');
            loadTemplates();

            // 清空表单
            document.getElementById('template-name').value = '';
            document.getElementById('template-description').value = '';
            document.getElementById('template-file').value = '';
            document.getElementById('template-default').checked = false;
        } else {
            alert('上传失败: ' + data.message);
        }
    } catch (error) {
        alert('上传失败: ' + error.message);
    }

    return false;
}

// 设置默认模板
async function setDefaultTemplate(templateId) {
    try {
        const response = await fetch(`/api/admin/templates/${templateId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ is_default: true })
        });

        const data = await response.json();

        if (data.success) {
            alert('已设为默认模板');
            loadTemplates();
        } else {
            alert('操作失败: ' + data.message);
        }
    } catch (error) {
        alert('操作失败: ' + error.message);
    }
}

// 删除模板
async function deleteTemplate(templateId) {
    if (!confirm('确定要删除此模板吗？')) {
        return;
    }

    try {
        const response = await fetch(`/api/admin/templates/${templateId}`, {
            method: 'DELETE'
        });

        const data = await response.json();

        if (data.success) {
            alert('模板已删除');
            loadTemplates();
        } else {
            alert('删除失败: ' + data.message);
        }
    } catch (error) {
        alert('删除失败: ' + error.message);
    }
}

// 关闭模态框
function closeModal(modalId) {
    document.getElementById(modalId).classList.remove('show');
}

// 退出登录
async function logout() {
    try {
        await fetch('/api/logout', { method: 'POST' });
        window.location.href = '/login';
    } catch (error) {
        console.error('退出登录失败:', error);
    }
}

// 页面加载时初始化
document.addEventListener('DOMContentLoaded', () => {
    loadDashboard();
});
