import os
from urllib.parse import urlparse, urljoin
from flask import Flask, render_template, redirect, url_for, flash, request, abort, send_from_directory
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect, CSRFError
from werkzeug.security import generate_password_hash, check_password_hash

from config import Config
from forms import RegisterForm, LoginForm
from models import db, User
from analysis.pipeline import run_pipeline, load_results, PipelineError, OUT


def is_safe_url(target):
    host = urlparse(request.host_url)
    test = urlparse(urljoin(request.host_url, target))
    return test.scheme in ('http', 'https') and host.netloc == test.netloc


def create_app():
    Config.validate()                                   
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)

    # Lab 10 database location: instance/app.db
    os.makedirs(app.instance_path, exist_ok=True)
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(app.instance_path, 'app.db')

    db.init_app(app)
    CSRFProtect(app)

    login_manager = LoginManager(app)
    login_manager.login_view = 'login'
    login_manager.login_message = 'Please sign in to access the research dashboard.'
    login_manager.login_message_category = 'warning'

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    with app.app_context():
        db.create_all()                                 

    
    @app.route('/')
    def index():
        return render_template('home.html')

    @app.route('/about')
    def about():
        return render_template('about.html')

    
    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for('dashboard'))
        form = RegisterForm()
        if form.validate_on_submit():
            hashed_pw = generate_password_hash(form.password.data)
            user = User(email=form.email.data.strip().lower(), password=hashed_pw)
            try:
                db.session.add(user)
                db.session.commit()
            except Exception:
                db.session.rollback()
                flash('Registration failed. Please try again.', 'danger')
                return render_template('register.html', form=form)
            flash('Account created successfully. You can now sign in.', 'success')
            return redirect(url_for('login'))
        return render_template('register.html', form=form)

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for('dashboard'))
        form = LoginForm()
        if form.validate_on_submit():
            user = User.query.filter_by(email=form.email.data.strip().lower()).first()
            if user and check_password_hash(user.password, form.password.data):
                login_user(user)
                nxt = request.args.get('next')
                if nxt and is_safe_url(nxt):
                    return redirect(nxt)
                return redirect(url_for('dashboard'))
            flash('Invalid email or password.', 'danger')
        return render_template('login.html', form=form)

    @app.route('/logout', methods=['POST'])
    @login_required
    def logout():
        logout_user()
        return redirect(url_for('signed_out'))

    @app.route('/signed-out')
    def signed_out():
        return render_template('signed_out.html')


    @app.route('/dashboard')
    @login_required
    def dashboard():
        return render_template('dashboard.html', r=load_results())

    @app.route('/data')
    @login_required
    def data_view():
        return render_template('data.html', r=load_results())

    @app.route('/analysis/run', methods=['POST'])
    @login_required
    def run_analysis():
        try:
            r = run_pipeline()
            flash(f"Analysis complete: {r['summary']['final_rows']} observations "
                  f"analyzed in {r['timing_s']} s.", 'success')
        except PipelineError as e:
            flash(str(e), 'danger')
        except Exception:
            app.logger.exception('Pipeline failed')
            flash('Unexpected error while running the analysis. See the server log.', 'danger')
        return redirect(url_for('dashboard'))

    @app.route('/outputs/<folder>/<path:filename>')
    @login_required
    def output_file(folder, filename):
        if folder not in ('static', 'animations', 'tables'):
            abort(404)
        return send_from_directory(os.path.join(OUT, folder), filename)

  
    @app.errorhandler(CSRFError)
    def csrf_error(e):
        flash('Your session expired or the form was invalid. Please try again.', 'warning')
        return redirect(url_for('login'))

    @app.errorhandler(404)
    def not_found(e):
        return render_template('error.html', code=404, message='Page not found.'), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template('error.html', code=500, message='Something went wrong.'), 500

    return app


app = create_app()

if __name__ == '__main__':
    app.run(debug=True)