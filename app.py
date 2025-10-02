from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from dotenv import load_dotenv
from functools import wraps
import os
import requests

# Carrega variáveis do arquivo .env
load_dotenv()

# Configuração inicial
app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'chave_secreta')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///usuario.db'
app.config['UPLOAD_FOLDER'] = 'uploads/'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # Limite de 16MB por upload

ACCESS_TOKEN = os.getenv('ACCESS_TOKEN')

# Inicializa o banco de dados
db = SQLAlchemy(app)

# Extensões permitidas para upload de música
ALLOWED_EXTENSIONS = {'mp3', 'wav', 'ogg'}

def permitido(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def login_obrigatorio(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'usuario_id' not in session:
            return redirect(url_for('login'))
        usuario = Usuario.query.get(session['usuario_id'])
        if not session.get('is_admin') and usuario.prazo_acesso and usuario.prazo_acesso < datetime.utcnow():
            return redirect(url_for('pagamento'))
        return f(*args, **kwargs)
    return decorated_function

# Modelo do banco de dados
class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    senha = db.Column(db.String(200), nullable=False)
    prazo_acesso = db.Column(db.DateTime, nullable=True)

# Rotas públicas
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro():
    if request.method == 'POST':
        nome = request.form['nome']
        email = request.form['email']
        senha = generate_password_hash(request.form['senha'])

        if Usuario.query.filter_by(email=email).first():
            flash('Este e-mail já está cadastrado.')
            return redirect(url_for('cadastro'))

        novo_usuario = Usuario(
            nome=nome,
            email=email,
            senha=senha,
            prazo_acesso=datetime.utcnow() + timedelta(days=30)
        )
        db.session.add(novo_usuario)
        db.session.commit()
        flash('Cadastro realizado com sucesso!')
        return redirect(url_for('login'))
    return render_template('cadastro.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        senha = request.form['senha']
        usuario = Usuario.query.filter_by(email=email).first()

        if usuario and check_password_hash(usuario.senha, senha):
            session['usuario_id'] = usuario.id
            session['is_admin'] = (usuario.email == 'admin@mkcloud.com')
            return redirect(url_for('admin_dashboard') if session['is_admin'] else 'dashboard')
        else:
            flash('Email ou senha incorretos.')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# Dashboard do usuário
@app.route('/dashboard')
@login_obrigatorio
def dashboard():
    if session.get('is_admin'):
        return redirect(url_for('admin_dashboard'))

    music_folder = os.path.join(app.root_path, 'static', 'musicas')
    songs = [f for f in os.listdir(music_folder) if permitido(f)] if os.path.exists(music_folder) else []
    return render_template('dashboard.html', songs=songs)

# Dashboard do administrador
@app.route('/admin/dashboard')
@login_obrigatorio
def admin_dashboard():
    if not session.get('is_admin'):
        flash('Acesso negado.')
        return redirect(url_for('login'))

    music_folder = os.path.join(app.root_path, 'static', 'musicas')
    songs = [f for f in os.listdir(music_folder) if permitido(f)] if os.path.exists(music_folder) else []
    usuarios = Usuario.query.order_by(Usuario.nome).all()
    return render_template('admin_dashboard.html', songs=songs, usuarios=usuarios)

@app.route('/admin/upload', methods=['GET', 'POST'])
@login_obrigatorio
def admin_upload():
    if not session.get('is_admin'):
        flash('Acesso negado.')
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        arquivos = request.files.getlist('arquivos')
        music_folder = os.path.join(app.root_path, 'static', 'musicas')
        os.makedirs(music_folder, exist_ok=True)

        enviados = 0
        for arquivo in arquivos:
            if arquivo.filename and permitido(arquivo.filename):
                caminho_arquivo = os.path.join(music_folder, arquivo.filename)
                arquivo.save(caminho_arquivo)
                enviados += 1

        flash(f'{enviados} música(s) enviada(s) com sucesso!')
        return redirect(url_for('admin_dashboard'))

    return render_template('admin_upload.html')

@app.route('/admin/remover_usuario/<int:id>', methods=['POST'])
@login_obrigatorio
def remover_usuario(id):
    if not session.get('is_admin'):
        flash('Acesso negado.')
        return redirect(url_for('dashboard'))

    usuario = Usuario.query.get(id)
    if usuario:
        db.session.delete(usuario)
        db.session.commit()
        flash('Usuário removido com sucesso!')
    else:
        flash('Usuário não encontrado.')
    return redirect(url_for('admin_dashboard'))

# Pagamento e QR Code
@app.route('/pagamento')
@login_obrigatorio
def pagamento():
    usuario = Usuario.query.get(session['usuario_id'])
    if usuario.prazo_acesso and usuario.prazo_acesso >= datetime.utcnow():
        return redirect(url_for('dashboard'))
    return render_template('pagamento.html')

@app.route('/gerar_qr_code')
@login_obrigatorio
def gerar_qr_code():
    usuario = Usuario.query.get(session['usuario_id'])
    if not usuario:
        return jsonify({'erro': 'Usuário não encontrado'}), 404

    url = 'https://api.mercadopago.com/v1/payments'
    headers = {
        'Authorization': f'Bearer {ACCESS_TOKEN}',
        'Content-Type': 'application/json'
    }
    data = {
        "transaction_amount": 100.00,
        "description": "Renovação de acesso por 30 dias",
        "payment_method_id": "pix",
        "payer": {"email": usuario.email}
    }
    response = requests.post(url, json=data, headers=headers)

    if response.status_code == 201:
        return jsonify(response.json())
    return jsonify({'erro': response.json()}), 400

# Inicialização
if __name__ == '__main__':
    if not os.path.exists('usuario.db'):
        with app.app_context():
            db.create_all()
    app.run(debug=True)
