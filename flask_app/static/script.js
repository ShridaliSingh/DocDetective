let currentSessionId = null
let currentAudio = null
let isloading = false

// ---------- small helpers ----------
function el(id){ return document.getElementById(id) }

function make(tag, className, text){
    const node = document.createElement(tag)
    if (className) node.className = className
    if (text !== undefined) node.textContent = text   // textContent, never innerHTML: prevents XSS
    return node
}

// An answer with **bold** and maths. Line breaks come from CSS. Built from text nodes, so it is XSS-safe.
function answerBubble(text){
    const bubble = make("div", "ans-bubble")
    text.split(/\*\*(.+?)\*\*/).forEach((part, i) => bubble.append(i % 2 ? make("strong", "", part) : part))
    if (window.renderMathInElement){   // KaTeX; if it did not load, the plain text still shows
        renderMathInElement(bubble, {throwOnError: false, delimiters: [
            {left: "\\[", right: "\\]", display: true},
            {left: "$$", right: "$$", display: true},
            {left: "\\(", right: "\\)", display: false}]})
    }
    return bubble
}

function toast(message){
    const box = make("div", "rejected_toast", message)
    document.body.appendChild(box)
    setTimeout(() => box.remove(), 4000)
}

// Every call to the server goes through here, so errors are handled in one place.
async function api(url, data, method){
    const options = method ? {method: method} : {}
    if (data !== undefined){
        options.method = "POST"
        if (data instanceof FormData){
            options.body = data
        } else {
            options.headers = {"Content-Type": "application/json"}
            options.body = JSON.stringify(data)
        }
    }
    let response
    try { response = await fetch(url, options) }
    catch { throw new Error("Could not reach the server. Check your connection.") }
    const result = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(result.error || "Something went wrong. Please try again.")
    return result
}

function showApp(username){
    el("full-username").textContent = username
    el("profile-initial").textContent = username[0].toUpperCase()
    el("welcome-username").textContent = "Hello, " + username + "!"
    el("login-screen").style.display = "none"
    el("main-screen").style.display = "block"
    loadsessions()
}

api("/check-session").then(function(data){
    if (data.success) showApp(data.username)
    else el("login-screen").style.display = "flex"
}).catch(function(){ el("login-screen").style.display = "flex" })

// ---------- sidebar ----------
async function loadsessions(){
    let list
    try { list = await api("/user-sessions") } catch { return }
    el("history-list").innerHTML = ""

    list.forEach(function(chat){
        const li = document.createElement("li")
        const name = make("span", "", chat.session_name || "New Chat")
        const pencil = make("i", "fa-solid fa-pencil")
        li.append(name, pencil)
        el("history-list").appendChild(li)
        let before = name.textContent

        li.addEventListener("click", function(){
            if (name.isContentEditable || chat.session_id === currentSessionId || isloading) return
            openSession(chat.session_id, name.textContent)
        })
        pencil.addEventListener("click", function(event){
            event.stopPropagation()
            before = name.textContent
            name.setAttribute("contenteditable", "true")
            name.focus()
        })
        name.addEventListener("keydown", function(event){
            if (event.key === "Enter"){ event.preventDefault(); name.blur() }
        })
        name.addEventListener("blur", async function(){
            name.setAttribute("contenteditable", "false")
            const after = name.textContent.trim()
            if (after === "" || after === before){ name.textContent = before; return }
            await rename(chat.session_id, after)
        })
    })
}

async function rename(sessionId, newName){
    try {
        await api("/update_session_name", {session_id: sessionId, session_name: newName})
        if (sessionId === currentSessionId) el("session-title").textContent = newName
    } catch (error) { toast(error.message) }
    loadsessions()
}

// Old chats can be continued: their documents are saved on the server.
async function openSession(sessionId, name){
    try {
        const data = await api("/session_history/" + sessionId)
        const documents = await api("/documents/" + sessionId)
        currentSessionId = sessionId
        el("chat-window").innerHTML = ""
        data.history.forEach(function(row){
            // Each file is shown with the question it was sent with (row[3] is that question's id).
            const names = documents.filter(d => d.history_id === row[3]).map(d => d.filename)
            if (names.length) el("chat-window").appendChild(make("div", "filenames-bubble", names.join(" , ")))
            el("chat-window").appendChild(make("div", "ques-bubble", row[0]))
            el("chat-window").appendChild(answerBubble(row[1]))
        })
        showChat()
        clearChips()
        // Files that were attached but not sent yet go back above the input box.
        documents.filter(d => d.history_id === null && d.status !== "failed")
                 .forEach(doc => addChip(sessionId, doc))
        el("session-title").textContent = name
    } catch (error) { toast(error.message) }
}

function showChat(){
    el("new-chat-content").style.display = "none"
    el("chat-window").style.display = "block"
}

function clearChips(){
    el("file-chips").innerHTML = ""
    el("file-chips").style.display = "none"
}

// A chat is created on the server only when it is first needed.
async function ensureSession(){
    if (currentSessionId === null){
        currentSessionId = (await api("/new_session", {})).new_session_id
    }
    return currentSessionId
}

// ---------- asking ----------
async function handleSend(){
    const question = el("text-input").value.trim()
    if (isloading || question === "") return
    if (el("file-chips").querySelector("[data-pending]")){
        toast("Your document is still being read. Please wait a moment.")
        return
    }
    isloading = true
    if (currentAudio){ currentAudio.pause(); currentAudio = null }
    el("feedback_bar")?.remove()

    const chips = [...el("file-chips").children]
    const files = make("div", "filenames-bubble", chips.map(chip => chip.firstChild.textContent).join(" , "))
    if (chips.length) el("chat-window").appendChild(files)
    const bubble = make("div", "ques-bubble", question)
    el("chat-window").appendChild(bubble)
    const loading = make("div", "load_bar")
    loading.appendChild(document.createElement("span"))
    el("chat-window").appendChild(loading)
    showChat()
    clearChips()
    el("text-input").value = ""
    el("text-input").style.height = "52px"
    el("send-button").style.display = "none"

    try {
        const sessionId = await ensureSession()
        const data = await api("/ask", {session_id: sessionId, ques: question})
        loading.remove()
        el("chat-window").appendChild(answerBubble(data.answer))
        if (data.session_name !== null){
            el("session-title").textContent = data.session_name
            loadsessions()
        }
        addFeedbackBar(data.history_id)
    } catch (error) {
        loading.remove()
        bubble.remove()
        files.remove()
        if (chips.length){
            el("file-chips").prepend(...chips)   // not sent, so the files go back too
            el("file-chips").style.display = "flex"
        }
        toast(error.message)
        el("text-input").value = question   // so the user can retry without retyping
        el("send-button").style.display = "block"
    } finally {
        isloading = false
    }
}

function addFeedbackBar(historyId){
    const bar = make("div", "feedback_bar")
    bar.id = "feedback_bar"
    const good = make("button", "feedback-positive", "\u{1F44D}")
    const bad = make("button", "feedback-negative", "\u{1F44E}")
    bar.append(good, bad)
    el("chat-window").appendChild(bar)

    good.addEventListener("click", () => bar.remove())
    bad.addEventListener("click", function(){
        if (bar.querySelector("textarea")) return
        const text = make("textarea", "ftext")
        text.placeholder = "What went wrong with this response?"
        const submit = make("button", "submit_button", "Submit")
        submit.style.display = "none"
        bar.append(text, submit)
        text.addEventListener("input", function(){
            submit.style.display = text.value.trim() === "" ? "none" : "block"
        })
        text.addEventListener("keydown", function(event){
            if (event.key === "Enter" && !event.shiftKey){ event.preventDefault(); submit.click() }
        })
        submit.addEventListener("click", function(){
            if (text.value.trim() === "") return
            bar.remove()
            api("/feedback", {feedback: text.value, history_id: historyId}).catch(error => toast(error.message))
        })
    })
}

// ---------- uploading ----------
// The upload returns at once; then we ask for each file's status until it is ready.
async function uploadFiles(files){
    const chips = el("file-chips")
    chips.style.display = "flex"
    const waiting = make("div", "", "Uploading...")
    waiting.dataset.pending = "1"
    chips.appendChild(waiting)
    try {
        const sessionId = await ensureSession()
        const form = new FormData()
        form.append("session_id", sessionId)
        files.forEach(file => form.append("files", file))
        const data = await api("/upload", form)
        if (data.rejected_names.length) toast("Not accepted: " + data.rejected_names.join(", "))
        // If the user has opened another chat meanwhile, the files wait in their own chat.
        if (sessionId === currentSessionId) data.documents.forEach(doc => addChip(sessionId, doc))
        loadsessions()   // a new chat with only a file must be in the sidebar too
    } catch (error) { toast(error.message) }
    waiting.remove()
    if (chips.children.length === 0) chips.style.display = "none"
}

// Shows one attached file above the input box, with a button to remove it.
function addChip(sessionId, doc){
    const chip = document.createElement("div")
    const cross = make("button", "chip-remove", "\u00D7")
    cross.title = "Remove this file"
    cross.addEventListener("click", () => removeFile(sessionId, doc, chip, cross))
    chip.append(make("span", "", doc.filename), cross)
    el("file-chips").appendChild(chip)
    el("file-chips").style.display = "flex"
    if (doc.status !== "ready"){
        chip.firstChild.textContent = "Reading " + doc.filename + "..."
        chip.dataset.pending = "1"
        waitUntilReady(sessionId, doc, chip)
    }
}

function removeChip(chip){
    chip.remove()
    if (el("file-chips").children.length === 0) el("file-chips").style.display = "none"
}

async function removeFile(sessionId, doc, chip, cross){
    cross.disabled = true
    try {
        await api("/documents/" + sessionId + "/" + doc.document_id, undefined, "DELETE")
        removeChip(chip)
        loadsessions()
    } catch (error) {
        cross.disabled = false
        toast(error.message)
    }
}

async function waitUntilReady(sessionId, doc, chip){
    while (chip.isConnected){
        await new Promise(resolve => setTimeout(resolve, 1000))
        let status
        try { status = (await api("/documents/" + sessionId)).find(d => d.document_id === doc.document_id) }
        catch { continue }   // a brief network problem: try again
        if (!chip.isConnected || !status) return   // the user removed it
        if (status.status === "ready"){
            delete chip.dataset.pending
            chip.firstChild.textContent = doc.filename
            return
        }
        if (status.status === "failed"){
            removeChip(chip)
            toast(doc.filename + ": " + status.error)
            return
        }
    }
}

document.getElementById("log-signin").addEventListener("click", function(){
    document.getElementById("login-div").style.display = "none" //hide file selector 
    document.getElementById("signin-div").style.display = "flex"//show file selector
    document.querySelector(".error-message")?.remove()
    document.querySelector(".server-error-message")?.remove()
    document.getElementById("login-username").value = ""
    document.getElementById("login-password").value = ""
    })

document.getElementById("sign-login").addEventListener("click", function(){
    document.getElementById("signin-div").style.display = "none" //hide file selector 
    document.getElementById("login-div").style.display = "flex"
    document.querySelector(".error-message")?.remove()
    document.querySelector(".server-error-message")?.remove()
    document.getElementById("signin-username").value = ""
    document.getElementById("signin-password").value = ""
    })

document.getElementById("login").addEventListener("click", function(){
    let error = document.createElement("p")
    error.className = "error-message"
    if (document.getElementById("login-username").value === "" || document.getElementById("login-password").value === ""){
        document.querySelector(".error-message")?.remove()
        document.querySelector(".server-error-message")?.remove()
        error.textContent = "Fill all required information."
        document.getElementById("login-div").appendChild(error)
        }
    else{
        document.querySelector(".error-message")?.remove()
        document.querySelector(".server-error-message")?.remove()

        fetch("/login", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({username: document.getElementById("login-username").value , password: document.getElementById("login-password").value})
        }).then(function(response){
            return response.json()
        }).then(function(data){
            let error = document.createElement("p")
            error.className = "server-error-message"
            if (!data["success"]){
                document.querySelector(".error-message")?.remove()
                document.querySelector(".server-error-message")?.remove()
                error.textContent = data["error"]
                document.getElementById("login-div").appendChild(error)
                }
            else{
                showApp(data["username"])
                }
            })
        } 
    })

document.getElementById("signin").addEventListener("click", function(){
    let error = document.createElement("p")
    error.className = "error-message"
    if (document.getElementById("signin-username").value === "" || document.getElementById("signin-password").value === ""){
        document.querySelector(".error-message")?.remove()
        document.querySelector(".server-error-message")?.remove()
        error.textContent = "Fill all required information."
        document.getElementById("signin-div").appendChild(error)
        }
    else{
        document.querySelector(".error-message")?.remove()
        document.querySelector(".server-error-message")?.remove()

        fetch("/signin", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({username: document.getElementById("signin-username").value , password: document.getElementById("signin-password").value})
        }).then(function(response){
            return response.json()
        }).then(function(data){
            let error = document.createElement("p")
            error.className = "server-error-message"
            if (!data["success"]){
                document.querySelector(".error-message")?.remove()
                document.querySelector(".server-error-message")?.remove()
                error.textContent = data["error"]
                document.getElementById("signin-div").appendChild(error)
                }
            else{
                showApp(data["username"])
                }
            })
        } 
    })

document.getElementById("toggle-login-password").addEventListener("click", function(){
    if (document.getElementById("login-password").type === "password"){
        document.getElementById("login-password").type = "text"
    }
    else{
        document.getElementById("login-password").type = "password"
    }
})

document.getElementById("toggle-signin-password").addEventListener("click", function(){
    if (document.getElementById("signin-password").type === "password"){
        document.getElementById("signin-password").type = "text"
    }
    else{
        document.getElementById("signin-password").type = "password"
    }
})

document.getElementById("logout").addEventListener("click", function(){
    fetch("/logout", {method: "POST"})
    .then(function(response){
        return response.json()
    }).then(function(data){
        if (data["success"]){
        document.getElementById("main-screen").style.display = "none" //hide it
        document.getElementById("login-screen").style.display = "flex"
        document.getElementById("login-username").value = ""
        document.getElementById("signin-username").value = ""
        document.getElementById("login-password").value = ""
        document.getElementById("signin-password").value = ""

        document.getElementById("chat-window").innerHTML = ""
        document.getElementById("session-title").textContent = ""
        document.getElementById("new-chat-content").style.display = "block"
        document.getElementById("input-bar").style.display = "block"
        document.getElementById("history-list").innerHTML = ""
        currentSessionId = null
        clearChips()
        }
    })
})

document.getElementById("sidebar-toggle").addEventListener("click", function(){
    document.querySelector(".side-panel").classList.toggle("expanded") 
})

document.getElementById("new-chat-wrapper").addEventListener("click", function(){
    if (isloading) return
    currentSessionId = null
    el("chat-window").innerHTML = ""
    el("chat-window").style.display = "none"
    el("new-chat-content").style.display = "block"
    el("session-title").textContent = ""
    clearChips()
})

document.getElementById("new-chat-plus-icon").addEventListener("click",function(){
    document.getElementById("input-files").click() //opens ths file input window
})

document.getElementById("input-files").addEventListener("change", function(){
    const files = [...this.files]
    this.value = ""   // lets the same file be chosen again later
    if (files.length) uploadFiles(files)
})

document.getElementById("text-input").addEventListener("input", function(){
    this.style.height = "52px"
    this.style.height = this.scrollHeight + "px"
    if (document.getElementById("text-input").value === ""){
        document.getElementById("send-button").style.display = "none"
    }
    else{
        document.getElementById("send-button").style.display = "block"
    }
})

document.getElementById("speak-icon").addEventListener("click", async function(){
    if (currentSessionId === null){ toast("Ask a question first."); return }
    const response = await fetch("/speak/" + currentSessionId)
    if (!response.ok){
        const problem = await response.json().catch(() => ({}))
        toast(problem.error || "Text-to-speech is unavailable right now.")
        return
    }
    if (currentAudio) currentAudio.pause()
    currentAudio = new Audio(URL.createObjectURL(await response.blob()))
    currentAudio.play()
})

document.getElementById("send-button").addEventListener("click", function(){
    handleSend()
})

document.getElementById("text-input").addEventListener("keydown", function(event){
    if (event.key === "Enter" && !event.shiftKey){
        event.preventDefault()
        handleSend()
    }
})


let titleBefore = ""

document.getElementById("session-title").addEventListener("click", function(){
    if (currentSessionId === null || this.isContentEditable) return
    titleBefore = this.textContent
    this.setAttribute("contenteditable", "true")
    this.focus()
})

document.getElementById("session-title").addEventListener("blur", function(){
    this.setAttribute("contenteditable", "false")
    const after = this.textContent.trim()
    if (after === "" || after === titleBefore){ this.textContent = titleBefore; return }
    rename(currentSessionId, after)
})

document.getElementById("session-title").addEventListener("keydown", function(event){
    if (event.key === "Enter"){ event.preventDefault(); this.blur() }
})
