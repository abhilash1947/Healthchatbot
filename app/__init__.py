from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_mail import Mail
from config import Config, TestingConfig
import os

# A dictionary to hold our configurations
config_by_name = {
    'default': Config,
    'testing': TestingConfig,
}

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
mail = Mail()

def create_app(config_name='default'):
    """
    Application factory function.
    """
    app = Flask(__name__.split('.')[0], instance_relative_config=True)
    app.config.from_object(config_by_name[config_name])

    # Correctly set template and static folder paths from the project root
    app.template_folder = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'templates'))
    app.static_folder = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'static'))

    # Ensure the instance folder exists
    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass

    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)

    # Import and register blueprints
    from .main import main as main_blueprint
    app.register_blueprint(main_blueprint)

    from .auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/auth')
    
    from .api import api as api_blueprint
    app.register_blueprint(api_blueprint, url_prefix='/api')


    from .models import User
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    if config_name != 'testing':
        with app.app_context():
            db.create_all()

    return app