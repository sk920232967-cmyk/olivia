/*
Olivia AI - Frontend Application Logic
Core frontend logic for chat UI, attachment handling, and voice input
*/

document.addEventListener("DOMContentLoaded", () => {
    // State management
    const state = {
        messageInput: null,
        sendBtn: null,
        messagesContainer: null,
        welcomeScreen: null,
        chatHistory: null,
        statusBadge: null,
        statusText: null,
        chats: JSON.parse(localStorage.getItem("oliviaChats")) || [],
        currentChatId: null,
        isSending: false,
        attachedFiles: [],
        theme: "dark",
    };

    // Initialize DOM elements
    const initDOM = () => {
        state.messageInput = document.getElementById("messageInput");
        state.sendBtn = document.getElementById("sendBtn");
        state.messagesContainer = document.getElementById("messagesContainer");
        state.welcomeScreen = document.getElementById("welcomeScreen");
        state.chatHistory = document.getElementById("chatHistory");
        state.statusBadge = document.getElementById("statusBadge");
        state.statusText = document.getElementById("statusText");

        // Set initial theme
        setTheme(state.theme);
    };

    // Theme management
    const setTheme = (theme) => {
        document.body.classList.toggle("light-theme", theme === "light");
        state.theme = theme;

        // Update theme buttons
        document.querySelectorAll(".theme-btn").forEach(btn => {
            btn.classList.toggle("active", btn.dataset.theme === theme);
        });
    };

    // Check backend status
    async function checkStatus() {
        try {
            const response = await fetch("/api/status");

            if (!response.ok) {
                throw new Error("Status unavailable");
            }

            const data = await response.json();

            if (data.mode === "offline") {
                state.statusBadge.classList.add("offline");
                state.statusText.textContent = "Offline Fallback";
            } else {
                state.statusBadge.classList.remove("offline");
                state.statusText.textContent = "Online";
            }
        } catch (error) {
            state.statusBadge.classList.add("offline");
            state.statusText.textContent = "Disconnected";
        }
    }

    // Create new chat
    function createNewChat() {
        state.currentChatId = Date.now().toString();
        state.messagesContainer.innerHTML = "";
        state.welcomeScreen.style.display = "block";
        state.messageInput.value = "";
        renderHistory();
        state.messageInput.focus();
    }

    // Render chat history from localStorage
    function renderHistory() {
        state.chatHistory.innerHTML = "";

        if (state.chats.length === 0) {
            state.chatHistory.innerHTML = `
                <div class="empty-history">
                    Your conversations will appear here.
                </div>
            `;
            return;
        }

        state.chats.forEach(chat => {
            const item = document.createElement("div");
            item.className = "history-item";

            if (chat.id === state.currentChatId) {
                item.classList.add("active");
            }

            const icon = document.createElement("i");
            icon.className = "fa-regular fa-message";

            const title = document.createElement("span");
            title.textContent = chat.title;

            item.appendChild(icon);
            item.appendChild(title);

            item.addEventListener("click", () => {
                state.currentChatId = chat.id;
                state.messagesContainer.innerHTML = chat.html;
                state.welcomeScreen.style.display = "none";
                renderMathAndMarkdown(state.messagesContainer);
                renderHistory();
            });

            state.chatHistory.appendChild(item);
        });
    }

    // Format message text with markdown and math
    function formatMessageText(text) {
        if (typeof marked !== "undefined" && typeof marked.parse === "function") {
            return marked.parse(text);
        }
        return text;
    }

    // Add message to UI
    function addMessage(role, text, images = []) {
        state.welcomeScreen.style.display = "none";

        const message = document.createElement("div");
        message.className = `message ${role}`;

        const avatar = document.createElement("div");
        avatar.className = "message-avatar";

        const icon = document.createElement("i");
        icon.className = role === "user"
            ? "fa-solid fa-user"
            : "fa-solid fa-wand-magic-sparkles";

        avatar.appendChild(icon);

        const content = document.createElement("div");
        content.className = "message-content";

        const name = document.createElement("div");
        name.className = "message-name";
        name.textContent = role === "user" ? "You" : "Olivia AI";

        const messageText = document.createElement("div");
        messageText.className = "message-text";

        if (role === "assistant") {
            messageText.innerHTML = formatMessageText(text);
            renderMathAndMarkdown(messageText);
        } else {
            messageText.textContent = text;
        }

        content.appendChild(name);
        content.appendChild(messageText);

        // Handle images
        if (images && images.length > 0) {
            const imgContainer = document.createElement("div");
            imgContainer.className = "message-images-preview";
            imgContainer.style.display = "flex";
            imgContainer.style.gap = "8px";
            imgContainer.style.flexWrap = "wrap";
            imgContainer.style.marginBottom = "10px";

            images.forEach(imgData => {
                if (imgData && imgData.startsWith("data:image/")) {
                    const thumb = document.createElement("img");
                    thumb.src = imgData;
                    thumb.style.maxWidth = "150px";
                    thumb.style.maxHeight = "150px";
                    thumb.style.borderRadius = "8px";
                    thumb.style.border = "1px solid var(--border)";
                    thumb.style.objectFit = "cover";
                    imgContainer.appendChild(thumb);
                }
            });
            content.appendChild(imgContainer);
        }

        message.appendChild(avatar);
        message.appendChild(content);

        state.messagesContainer.appendChild(message);

        // Scroll to bottom
        document.getElementById("chatArea").scrollTop =
            document.getElementById("chatArea").scrollHeight;

        return message;
    }

    // Save chat to localStorage
    function saveChat() {
        if (!state.currentChatId) return;

        const titleEl = state.messagesContainer.querySelector(".message.user .message-text");
        const title = titleEl ? titleEl.textContent || "New Conversation" : "New Conversation";

        const chatData = {
            id: state.currentChatId,
            title: title.substring(0, 35),
            html: state.messagesContainer.innerHTML
        };

        const existingIndex = state.chats.findIndex(chat => chat.id === state.currentChatId);

        if (existingIndex !== -1) {
            state.chats[existingIndex] = chatData;
        } else {
            state.chats.unshift(chatData);
        }

        localStorage.setItem("oliviaChats", JSON.stringify(state.chats));
        renderHistory();
    }

    // Send message to backend
    async function sendMessage(customMessage = null) {
        if (state.isSending) return;

        const text = (customMessage || state.messageInput.value).trim();

        if (!text && state.attachedFiles.length === 0) return;

        let fullText = text;
        if (state.attachedFiles.length > 0) {
            const fileNames = state.attachedFiles.map(f => f.name).join(", ");
            fullText += `\n\n[Attached Files: ${fileNames}]`;
        }

        if (!state.currentChatId) {
            state.currentChatId = Date.now().toString();
        }

        state.isSending = true;
        state.sendBtn.disabled = true;
        state.messageInput.value = "";
        state.messageInput.style.height = "35px";

        // Save attached files info and reset
        const filesToSend = [...state.attachedFiles];
        state.attachedFiles = [];
        updateAttachmentUI();

        // Extract user images
        const userImages = filesToSend.filter(f => f.type && f.type.startsWith("image/")).map(f => f.data);
        addMessage("user", fullText, userImages);

        const loading = addMessage("assistant", "Olivia is thinking...");

        // Store reference to loading element for update
        loading.querySelector(".message-text").classList.add("typing");

        try {
            const customApiKey = localStorage.getItem("oliviaApiKey") || "";

            const response = await fetch("/api/chat", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    message: fullText,
                    files: filesToSend,
                    api_key: customApiKey
                })
            });

            if (!response.ok) {
                throw new Error("Server error: " + response.status);
            }

            const data = await response.json();

            // Remove loading state
            loading.remove();

            const reply = data.reply || data.response || "I couldn't generate a response.";

            addMessage("assistant", reply);

            if (data.mode === "offline") {
                state.statusBadge.classList.add("offline");
                state.statusText.textContent = "Offline Fallback";
            } else {
                state.statusBadge.classList.remove("offline");
                state.statusText.textContent = "Online";
            }

            saveChat();

        } catch (error) {
            loading.remove();

            addMessage(
                "assistant",
                "Sorry! I couldn't connect to the server. Please check that your Python backend is running."
            );

            console.error(error);
        } finally {
            state.isSending = false;
            state.sendBtn.disabled = false;
            state.messageInput.focus();
        }
    }

    // Event listeners
    document.getElementById("newChat").addEventListener("click", createNewChat);

    state.sendBtn.addEventListener("click", () => sendMessage());

    state.messageInput.addEventListener("keydown", function(event) {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            sendMessage();
        }
    });

    // Auto resize textarea
    state.messageInput.addEventListener("input", function() {
        this.style.height = "auto";
        this.style.height = Math.min(this.scrollHeight, 150) + "px";
    });

    // Suggestion cards
    document.querySelectorAll(".suggestion-card").forEach(card => {
        card.addEventListener("click", () => {
            const prompt = card.dataset.prompt;
            sendMessage(prompt);
        });
    });

    // File attachment selection
    const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10 MB
    const ALLOWED_IMAGE_TYPES = ["image/png", "image/jpeg", "image/jpg", "image/webp"];

    const attachmentPreviewContainer = document.getElementById("attachmentPreviewContainer");

    function updateAttachmentUI() {
        if (state.attachedFiles.length === 0) {
            attachmentPreviewContainer.style.display = "none";
            attachmentPreviewContainer.innerHTML = "";
            return;
        }

        attachmentPreviewContainer.style.display = "flex";
        attachmentPreviewContainer.innerHTML = "";

        state.attachedFiles.forEach((file, index) => {
            const item = document.createElement("div");
            item.className = "preview-item";

            if (file.type && file.type.startsWith("image/")) {
                const img = document.createElement("img");
                img.src = file.data;
                item.appendChild(img);
            } else {
                const icon = document.createElement("div");
                icon.className = "file-icon";
                icon.textContent = "📄";
                item.appendChild(icon);
            }

            // Remove button
            const removeBtn = document.createElement("button");
            removeBtn.className = "remove-file-btn";
            removeBtn.textContent = "×";
            removeBtn.style.cssText = `
                position: absolute;
                top: 5px;
                right: 5px;
                background: rgba(255,0,0,0.1);
                color: #ff5f57;
                width: 20px;
                height: 20px;
                border-radius: 50%;
                font-size: 12px;
                cursor: pointer;
                line-height: 18px;
            `;
            removeBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                removeFile(index);
            });
            item.appendChild(removeBtn);

            attachmentPreviewContainer.appendChild(item);
        });
    }

    function removeFile(index) {
        state.attachedFiles.splice(index, 1);
        updateAttachmentUI();
    }

    // Attach file button click
    document.getElementById("attachBtn").addEventListener("click", () => {
        document.getElementById("fileInput").click();
    });

    document.getElementById("fileInput").addEventListener("change", (event) => {
        const files = Array.from(event.target.files);

        files.forEach(file => {
            if (file.size > MAX_FILE_SIZE) {
                alert(`File ${file.name} exceeds the ${MAX_FILE_SIZE / (1024 * 1024)} MB limit.`);
                return;
            }

            if (file.type && !ALLOWED_IMAGE_TYPES.includes(file.type) &&
                !file.type.startsWith("image/")) {
                alert(`File type ${file.type} is not supported.`);
                return;
            }

            // Read file as data URL
            const reader = new FileReader();
            reader.onload = (e) => {
                state.attachedFiles.push({
                    name: file.name,
                    type: file.type,
                    data: e.target.result
                });
                updateAttachmentUI();
            };
            reader.readAsDataURL(file);
        });

        // Reset file input
        event.target.value = "";
    });

    // Voice input placeholder (will be integrated with backend)
    document.getElementById("voiceBtn").addEventListener("click", () => {
        // TODO: Integrate with Web Speech API or backend voice processing
        alert("Voice input feature coming soon!");
    });

    // Theme toggle
    document.querySelectorAll(".theme-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const newTheme = btn.dataset.theme;
            setTheme(newTheme);
        });
    });

    // Settings modal
    const settingsModal = document.getElementById("settingsModal");
    const closeSettings = document.getElementById("closeSettings");
    const saveSettings = document.getElementById("saveSettings");
    const apiKeyInput = document.getElementById("apiKeyInput");

    // Open/close settings
    document.getElementById("topSettings").addEventListener("click", () => {
        settingsModal.style.display = "flex";
    });

    closeSettings.addEventListener("click", () => {
        settingsModal.style.display = "none";
    });

    // Save settings
    saveSettings.addEventListener("click", () => {
        const apiKey = apiKeyInput.value.trim();
        if (apiKey) {
            localStorage.setItem("oliviaApiKey", apiKey);
            // Update status
            checkStatus();
            settingsModal.style.display = "none";
            alert("API key saved successfully!");
        } else {
            alert("Please enter a valid API key.");
        }
    });

    // Close modal on overlay click
    settingsModal.addEventListener("click", (e) => {
        if (e.target === settingsModal) {
            settingsModal.style.display = "none";
        }
    });

    // Initialize
    initDOM();
    checkStatus();
    setInterval(checkStatus, 15000);
    renderHistory();

    // Enter to send (already handled in sendMessage keydown, but double-check)
    state.messageInput.addEventListener("keydown", function(event) {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            sendMessage();
        }
    });
});
