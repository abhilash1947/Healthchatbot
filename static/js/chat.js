document.addEventListener('DOMContentLoaded', () => {
    // --- DOM Elements ---
    const chatBox = document.getElementById('chat-box');
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const typingIndicator = document.querySelector('.typing-indicator');
    const recordBtn = document.getElementById('record-btn');
    const attachBtn = document.getElementById('attach-btn');
    const imageInput = document.getElementById('image-input');
    const status = document.getElementById('status');

    // --- State ---
    let recorder;
    let isRecording = false;
    let attachedImage = null;

    const transcribeAudio = async (audioBlob) => {
        const formData = new FormData();
        formData.append('audio', audioBlob, 'recording.wav');
        if(status) status.textContent = 'Transcribing...';
        try {
            const response = await fetch('/api/transcribe', {
                method: 'POST',
                body: formData,
            });
            const data = await response.json();
            if (data.text) {
                userInput.value = data.text;
            } else {
                if(status) status.textContent = 'Transcription failed.';
            }
        } catch (error) {
            console.error('Error transcribing audio:', error);
            if(status) status.textContent = 'Error transcribing.';
        } finally {
            if(status) status.textContent = '';
        }
    };

    if(recordBtn) {
        recordBtn.addEventListener('click', async () => {
            if (recordBtn.disabled) return;

            if (isRecording) {
                recorder.stopRecording(() => {
                    const blob = recorder.getBlob();
                    transcribeAudio(blob);
                    recorder.destroy();
                    recorder = null;
                    isRecording = false;
                    recordBtn.innerHTML = "<i class='bx bxs-microphone'></i>";
                    recordBtn.classList.remove('is-recording'); // Remove class
                    sendBtn.disabled = false; // Enable other buttons
                    attachBtn.disabled = false;
                    if(status) status.textContent = '';
                });
            } else {
                try {
                    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                    recorder = new RecordRTC(stream, {
                        type: 'audio',
                        mimeType: 'audio/wav',
                        recorderType: RecordRTC.StereoAudioRecorder, // or RecordRTC.StereoAudioRecorder
                        numberOfAudioChannels: 1,
                    });
                    recorder.startRecording();
                    isRecording = true;
                    recordBtn.innerHTML = "<i class='bx bxs-stop-circle'></i>";
                    recordBtn.classList.add('is-recording'); // Add class
                    sendBtn.disabled = true; // Disable other buttons
                    attachBtn.disabled = true;
                    if(status) status.textContent = 'Recording...';
                } catch (error) {
                    console.error("Could not access microphone:", error);
                    if(status) status.textContent = "Microphone access denied. Please check browser permissions.";
                    if(recordBtn) {
                        recordBtn.disabled = true;
                        recordBtn.style.backgroundColor = '#ccc';
                    }
                }
            }
        });
    }

    // --- Image Attachment ---
    if(attachBtn) {
        attachBtn.addEventListener('click', () => imageInput.click());
    }

    if(imageInput) {
        imageInput.addEventListener('change', (event) => {
            const file = event.target.files[0];
            if (!file) return;

            const reader = new FileReader();
            reader.onload = (e) => {
                attachedImage = e.target.result;
                appendMessage(`Image attached: ${file.name}`, 'user-message attachment-notice');
                const imgPreview = document.createElement('img');
                imgPreview.src = attachedImage;
                imgPreview.style.maxWidth = '200px';
                imgPreview.style.borderRadius = '10px';
                chatBox.appendChild(imgPreview);
                chatBox.scrollTop = chatBox.scrollHeight;
            };
            reader.readAsDataURL(file);
        });
    }


    // --- Message Sending ---
    const sendMessage = async () => {
        const messageText = userInput.value.trim();
        if (!messageText && !attachedImage) return;

        let endpoint = '/api/chat';
        const headers = { 'Content-Type': 'application/json' };
        const body = { message: messageText };

        // Create the user message element
        const userMsgDiv = document.createElement('div');
        userMsgDiv.className = 'message user-message';
        
        // If there's an image, add it to the message bubble
        if (attachedImage) {
            const imgElement = document.createElement('img');
            imgElement.src = attachedImage;
            imgElement.style.maxWidth = '100%';
            imgElement.style.borderRadius = '8px';
            imgElement.style.marginTop = '10px';
            imgElement.style.display = 'block';
            
            // Add text if present, otherwise just image
            if (messageText) {
                const textSpan = document.createElement('span');
                textSpan.textContent = messageText;
                userMsgDiv.appendChild(textSpan);
                userMsgDiv.appendChild(document.createElement('br'));
            }
            userMsgDiv.appendChild(imgElement);

            endpoint = '/api/chat_with_image';
            body.image = attachedImage;
        } else {
            userMsgDiv.textContent = messageText;
        }

        chatBox.appendChild(userMsgDiv);
        chatBox.scrollTop = chatBox.scrollHeight;
        
        userInput.value = '';
        attachedImage = null; 
        // Reset file input
        imageInput.value = '';
        
        // Remove only the preview notice, NOT the image we just added to the chat
        document.querySelectorAll('.attachment-notice').forEach(el => el.remove());

        typingIndicator.style.display = 'block';

        try {
            const response = await fetch(endpoint, {
                method: 'POST',
                headers: headers,
                body: JSON.stringify(body),
            });

            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);

            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let botMessageElement = appendMessage('', 'bot-message');
            let fullResponse = "";

            while (true) {
                const { done, value } = await reader.read();
                if (done) {
                    typingIndicator.style.display = 'none';
                    break;
                }
                fullResponse += decoder.decode(value, { stream: true });
                botMessageElement.innerHTML = parseResponse(fullResponse);
            }

        } catch (error) {
            console.error('Error fetching chat response:', error);
            appendMessage('Sorry, something went wrong. Please try again.', 'bot-message error');
            typingIndicator.style.display = 'none';
        }
    };

    if(sendBtn) {
        sendBtn.addEventListener('click', sendMessage);
    }
    if(userInput) {
        userInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                sendMessage();
            }
        });
    }

    // --- Helper Functions ---
    const appendMessage = (text, className) => {
        const messageElement = document.createElement('div');
        messageElement.className = `message ${className}`;
        messageElement.textContent = text;
        chatBox.appendChild(messageElement);
        chatBox.scrollTop = chatBox.scrollHeight;
        return messageElement;
    };

    const parseResponse = (text) => {
        return text.replace(/\n/g, '<br>');
    };

    // --- Predefined Questions ---
    document.querySelectorAll('.predefined-question').forEach(button => {
        button.addEventListener('click', () => {
            userInput.value = button.textContent;
            sendMessage();
        });
    });

    // --- Search ---
    const searchBtn = document.getElementById('search-btn');
    const searchInput = document.getElementById('search-input');

    const search = async () => {
        const query = searchInput.value.trim();
        if (!query) return;

        try {
            const response = await fetch(`/api/search?query=${query}`);
            const results = await response.json();

            chatBox.innerHTML = ''; // Clear chat box
            if (results.length > 0) {
                results.forEach(result => {
                    appendMessage(result.user_input, 'user-message');
                    appendMessage(result.ai_response, 'bot-message');
                });
            } else {
                appendMessage('No results found.', 'bot-message');
            }
        } catch (error) {
            console.error('Error searching chat history:', error);
            appendMessage('Error searching chat history.', 'bot-message error');
        }
    };

    if (searchBtn) {
        searchBtn.addEventListener('click', search);
    }

    if (searchInput) {
        searchInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                search();
            }
        });
    }
});
