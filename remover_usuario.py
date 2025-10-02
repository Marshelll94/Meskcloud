from app import db, Usuario  # Corrigido: 'Usuario' com U maiúsculo
from flask import Flask

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///usuario.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

email_para_remover = 'sabrinadaluz322@gmail.com'  # Substitua pelo e-mail do usuário que você quer remover

with app.app_context():
    usuario = Usuario.query.filter_by(email=email_para_remover).first()
    if usuario:
        db.session.delete(usuario)
        db.session.commit()
        print(f"Usuário {email_para_remover} removido com sucesso!")
    else:
        print("Usuário não encontrado.")
