from flask import request, jsonify, Response, make_response, current_app, render_template
from flask_login import login_required, current_user
from flask_mail import Message
from . import api
from .. import db, mail
from ..models import InteractionHistory, Feedback
from sqlalchemy import or_
import os
import io
from groq import Groq
from datetime import datetime

@api.route('/chat', methods=['POST'])
@login_required
def chat():
    user_input = request.json.get('message')
    if not user_input:
        return jsonify({'error': 'No message provided'}), 400

    user_id = current_user.id
    app = current_app._get_current_object()

    def generate(user_id, app):
        full_response = ""
        try:
            client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
            stream = client.chat.completions.create(
                messages=[{"role": "user", "content": user_input}],
                model="meta-llama/llama-4-scout-17b-16e-instruct",
                stream=True,
            )

            for chunk in stream:
                content = chunk.choices[0].delta.content
                if content:
                    full_response += content
                    yield content

        except Exception as e:
            yield f"Error: {str(e)}"
        
        finally:
            # Save interaction to database after streaming is complete or if error occurs
            with app.app_context():
                try:
                    if full_response: # Only save if we got some response
                        interaction = InteractionHistory(user_input=user_input, ai_response=full_response, user_id=user_id)
                        db.session.add(interaction)
                        db.session.commit()
                except Exception as e:
                    print(f"Error saving to database: {e}")

    return Response(generate(user_id, app), mimetype='text/event-stream')

@api.route('/transcribe', methods=['POST'])
@login_required
def transcribe():
    if 'audio' not in request.files:
        return jsonify({'error': 'No audio file provided'}), 400

    audio_file = request.files['audio']

    try:
        client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
        transcription = client.audio.transcriptions.create(
            file=("recording.wav", audio_file.read()),
            model="whisper-large-v3",
        )
        return jsonify({'text': transcription.text})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/chat_with_image', methods=['POST'])
@login_required
def chat_with_image():
    user_input = request.json.get('message')
    base64_image = request.json.get('image')

    if not user_input or not base64_image:
        return jsonify({'error': 'No message or image provided'}), 400

    user_id = current_user.id
    app = current_app._get_current_object()

    def generate(user_id, app):
        full_response = ""
        try:
            client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
            stream = client.chat.completions.create(
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_input},
                            {"type": "image_url", "image_url": {"url": base64_image}},
                        ],
                    }
                ],
                model="meta-llama/llama-4-maverick-17b-128e-instruct",
                temperature=0.7,
                max_tokens=1024,
                stream=True,
            )

            for chunk in stream:
                content = chunk.choices[0].delta.content
                if content:
                    full_response += content
                    yield content

        except Exception as e:
            yield f"Error: {str(e)}"
            
        finally:
             with app.app_context():
                try:
                    if full_response:
                        interaction = InteractionHistory(user_input=user_input, ai_response=full_response, user_id=user_id)
                        db.session.add(interaction)
                        db.session.commit()
                except Exception as e:
                    print(f"Error saving to database: {e}")

    return Response(generate(user_id, app), mimetype='text/event-stream')


@api.route('/search')
@login_required
def search():
    query = request.args.get('query')
    if not query:
        return jsonify([])

    results = InteractionHistory.query.filter(
        InteractionHistory.user_id == current_user.id,
        or_(
            InteractionHistory.user_input.ilike(f'%{query}%'),
            InteractionHistory.ai_response.ilike(f'%{query}%')
        )
    ).all()

    return jsonify([{'user_input': r.user_input, 'ai_response': r.ai_response} for r in results])

@api.route('/export')
@login_required
def export():
    interactions = InteractionHistory.query.filter_by(user_id=current_user.id).all()

    output = io.StringIO()
    output.write("Chat History\n\n")
    for interaction in interactions:
        output.write(f"Timestamp: {interaction.timestamp}\n")
        output.write(f"You: {interaction.user_input}\n")
        output.write(f"Chatbot: {interaction.ai_response}\n\n")
        
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=chat_history.txt"
    response.headers["Content-type"] = "text/plain"
    
    return response

@api.route('/email_history', methods=['POST'])
@login_required
def email_history():
    try:
        interactions = InteractionHistory.query.filter_by(user_id=current_user.id).all()
        
        if not interactions:
             return jsonify({'error': 'No chat history to send.'}), 400

        # Render HTML template for email
        html_body = render_template(
            'email/chat_history.html', 
            history_data=interactions, 
            user_name=current_user.username,
            now=datetime.utcnow()
        )
        
        # Create a plain text version as fallback
        plain_text_body = "Your Chat History with Public Health Bot\n\n"
        for interaction in interactions:
            plain_text_body += f"[{interaction.timestamp.strftime('%Y-%m-%d %H:%M')}]\n"
            plain_text_body += f"You: {interaction.user_input}\n"
            plain_text_body += f"Bot: {interaction.ai_response}\n"
            plain_text_body += "-" * 40 + "\n"

        msg = Message(
            subject="Your Chat History - Public Health Bot",
            recipients=[current_user.username], # Assuming username is email
            body=plain_text_body,
            html=html_body
        )
        mail.send(msg)
        return jsonify({'success': True, 'message': f'History sent to {current_user.username}'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/feedback', methods=['POST'])
@login_required
def feedback():
    interaction_id = request.json.get('interaction_id')
    rating = request.json.get('rating')

    if not interaction_id or not rating:
        return jsonify({'error': 'Missing interaction ID or rating'}), 400

    feedback_entry = Feedback(interaction_id=interaction_id, rating=rating)
    db.session.add(feedback_entry)
    db.session.commit()

    return jsonify({'success': True})