let currentSessionId = null
let currentAudio = null
let currentHistoryId = null
let oldText = ""
let isloading = false

fetch("/check-session")
    .then(function(response){
        return response.json()
    }).then(function(data){
        if (data["success"]){
            document.getElementById("full-username").textContent = data["username"]
            document.getElementById("login-screen").style.display = "none" //hide it
            document.getElementById("main-screen").style.display = "block"
            document.getElementById("profile-initial").textContent = data["username"][0].toUpperCase()
            document.getElementById("welcome-username").textContent = "Hello, " + data["username"] + "!"

            loadsessions()
        }
        else{
            document.getElementById("login-screen").style.display = "flex"
        }
    })

function loadsessions(){
    document.getElementById("history-list").innerHTML = ""
    fetch("/user-sessions")
    .then(function(response){
        return response.json()
    }).then(function(data){ //list of dictionaries is coming in as data
        if (data.length === 0){
            return
        }
        else{
            data.forEach(function(session){
                element = document.createElement("li")
                let name_span = document.createElement("span")
                element.dataset.sessionid = session["session_id"]
                name_span.textContent = session["session_name"] ? session["session_name"] : "New Chat"
                element.appendChild(name_span)
            
                rename_icon = document.createElement("i")
                rename_icon.className = "fa-solid fa-pencil"
                element.appendChild(rename_icon)
                document.getElementById("history-list").appendChild(element)

                
                rename_icon.addEventListener("click", function(event){
                    event.stopPropagation()
                    const li = this.parentElement  // the li that contains this icon
                    oldText = name_span.textContent
                    name_span.setAttribute("contenteditable", "true")
                    name_span.textContent = "" 
                    name_span.focus()
                })
        
                name_span.addEventListener("keydown", function(event){
                    if (event.key === "Enter"){
                    event.preventDefault()
                    name_span.blur()
                }
                })

                name_span.addEventListener("blur", function(){
                new_text = name_span.textContent.trim()
                
                if (oldText != new_text){
                    fetch("/update_session_name", {
                        method: "POST",
                        headers: {"Content-Type":"application/json"},
                        body: JSON.stringify({"session_id" : element.dataset.sessionid, "session_name" : new_text })
                    }).then(function(response){
                        return response.json()
                    }).then(function(data){
                        if (data["success"] === true){
                            loadsessions()
                            if (element.dataset.sessionid == currentSessionId){
                            document.getElementById("session-title").textContent = new_text
                            }
                        }
                    })
                }
                name_span.setAttribute("contenteditable", "false")
                    
                })

                thissessionid = element.dataset.sessionid 
                if (thissessionid != currentSessionId){
                element.addEventListener("click", function(){
                    const sessionId = this.dataset.sessionid
                    fetch("/session_history/" + sessionId)
                    .then(function(response){
                        return response.json()
                    }).then(function(data){
                        sess_hist = data["history"] //list of tuples

                        document.getElementById("chat-window").innerHTML = ""

                        for (i = 0; i < sess_hist.length; i++){
                            let ques = sess_hist[i][0]
                            let ans = sess_hist[i][1]

                            let pques = document.createElement("div")
                            pques.className = "past_ques-bubble"
                            pques.textContent = ques
                            document.getElementById("chat-window").appendChild(pques)

                            let pans = document.createElement("div")
                            pans.className = "past_ans-bubble"
                            pans.textContent = ans
                            document.getElementById("chat-window").appendChild(pans)
                        }

                        document.getElementById("chat-window").style.display = "block"
                        document.getElementById("new-chat-content").style.display = "none"
                        document.getElementById("input-bar").style.display = "none"

                        document.getElementById("session-title").textContent = name_span.textContent

                        currentSessionId = sessionId
                        loadsessions()
                    })
                })
            }
            })
        }
    })
}

function handleSend(){
    if (isloading === true) return

    if (currentAudio){
    currentAudio.pause()
    currentAudio = null
    }

    document.getElementById("text-input").style.height = "52px"
    document.getElementById("feedback_bar")?.remove()
    f = []
    if (document.getElementById("file-chips").children.length > 0){
        for (let i = 0; i < document.getElementById("file-chips").children.length; i++){
        f.push(document.getElementById("file-chips").children[i].textContent)
        }
    }

    if (f.length > 0){
        let filenames = document.createElement("div")
        filenames.className = "filenames-bubble"

        for (let i = 0; i < f.length ; i++){
            filenames.append(f[i] + " , ")
        }

        document.getElementById("chat-window").appendChild(filenames)
    }

    if (document.getElementById("text-input").value != ""){
        let ques = document.createElement("div")
        ques.className = "ques-bubble"
        ques.textContent = document.getElementById("text-input").value
        document.getElementById("chat-window").appendChild(ques)
        document.getElementById("new-chat-content").style.display = "none"
        document.getElementById("chat-window").style.display = "block"
        document.getElementById("text-input").value = ""
        document.getElementById("send-button").style.display = "none"

        if (currentSessionId === null){
        fetch("/new_session")
        .then(function(response){ return response.json() })
        .then(function(data){
            currentSessionId = data["new_session_id"]
            isloading = true

            let loading = document.createElement("div")
            loading.className = "load_bar"
            loading.id = "loading_bar"
            loading.appendChild(document.createElement("span"))
            document.getElementById("chat-window").appendChild(loading)

            fetch("/ask",{
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({"ques" : ques.textContent})
            }).then(function(response){
                return response.json()
            }).then(function(data){
                isloading = false
                let ans = document.createElement("div")
                ans.className = "ans-bubble"
                ans.textContent = data["answer"]
                document.getElementById("loading_bar").remove()
                document.getElementById("chat-window").appendChild(ans)

                document.getElementById("text-input").value = ""
                document.getElementById("text-input").style.height = "52px"
                document.getElementById("file-chips").innerHTML = ""
                document.getElementById("file-chips").style.display = "none"

                if (data["session_name"] != null){
                    document.getElementById("session-title").textContent = data["session_name"]
                    loadsessions()
                }

                let fbbar = document.createElement("div")
                fbbar.className = "feedback_bar"
                fbbar.id = "feedback_bar"

                let feed_positive = document.createElement("button")
                feed_positive.className = "feedback-positive"
                feed_positive.id = "feedback_positive"
                feed_positive.textContent = "👍"

                let feed_negative = document.createElement("button")
                feed_negative.className = "feedback-negative"
                feed_negative.id = "feedback_negative"
                feed_negative.textContent = "👎"

                fbbar.appendChild(feed_positive)
                fbbar.appendChild(feed_negative)
                document.getElementById("chat-window").appendChild(fbbar)

                currentHistoryId = data["history_id"]

                feed_positive.addEventListener("click", function(){
                    document.getElementById("feedback_bar").remove()
                })

                feed_negative.addEventListener("click", function(){
                    if (document.getElementById("f_text")){
                        return
                    }

                    let feed_text = document.createElement("textarea")
                    feed_text.className = "ftext"
                    feed_text.id = "f_text"
                    feed_text.placeholder = "What went wrong with this response?"
                    fbbar.appendChild(feed_text)

                    let submit = document.createElement("button")
                    submit.className = "submit_button"
                    submit.id = "submit"
                    submit.textContent = "Submit"
                    submit.style.display = "none"
                    fbbar.appendChild(submit)

                    feed_text.addEventListener("input", function(){
                        if (document.getElementById("f_text").value === ""){
                            document.getElementById("submit").style.display = "none"
                        }
                        else{
                            document.getElementById("submit").style.display = "block"
                        }
                    })

                    feed_text.addEventListener("keydown", function(event){
                    if (event.key === "Enter" && !event.shiftKey){
                        event.preventDefault()
                        submit.click()
                        }
                    })

                    submit.addEventListener("click", function(){
                        fbbar.remove()

                        fetch("/feedback",{
                            method: "POST",
                            headers: {"Content-Type":"application/json"},
                            body: JSON.stringify({"feedback" : feed_text.value, "history_id" : currentHistoryId})
                        })
                    })
                })
            })
        }).catch(function(){
                isloading = false
            })
            } else {
                isloading = true

            let loading = document.createElement("div")
            loading.className = "load_bar"
            loading.id = "loading_bar"
            loading.appendChild(document.createElement("span"))
            document.getElementById("chat-window").appendChild(loading)

            fetch("/ask", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({"ques" : ques.textContent})
            }).then(function(response){
                return response.json()
            }).then(function(data){
                isloading = false
                let ans = document.createElement("div")
                ans.className = "ans-bubble"
                ans.textContent = data["answer"]
                document.getElementById("loading_bar").remove()
                document.getElementById("chat-window").appendChild(ans)

                document.getElementById("text-input").value = ""
                document.getElementById("text-input").style.height = "52px"
                document.getElementById("file-chips").innerHTML = ""
                document.getElementById("file-chips").style.display = "none"

                if (data["session_name"] != null){
                    document.getElementById("session-title").textContent = data["session_name"]
                }

                let fbbar = document.createElement("div")
                fbbar.className = "feedback_bar"
                fbbar.id = "feedback_bar"

                let feed_positive = document.createElement("button")
                feed_positive.className = "feedback-positive"
                feed_positive.id = "feedback_positive"
                feed_positive.textContent = "👍"

                let feed_negative = document.createElement("button")
                feed_negative.className = "feedback-negative"
                feed_negative.id = "feedback-negative"
                feed_negative.textContent = "👎"

                fbbar.appendChild(feed_positive)
                fbbar.appendChild(feed_negative)
                document.getElementById("chat-window").appendChild(fbbar)

                currentHistoryId = data["history_id"]

                feed_positive.addEventListener("click", function(){
                    document.getElementById("feedback_bar").remove()
                })

                feed_negative.addEventListener("click", function(){
                    if (document.getElementById("f_text")){
                        return
                    }
                    let feed_text = document.createElement("textarea")
                    feed_text.className = "ftext"
                    feed_text.id = "f_text"
                    feed_text.placeholder = "What went wrong with this response?"
                    fbbar.appendChild(feed_text)

                    let submit = document.createElement("button")
                    submit.className = "submit_button"
                    submit.id = "submit"
                    submit.textContent = "Submit"
                    submit.style.display = "none"
                    fbbar.appendChild(submit)

                    feed_text.addEventListener("input", function(){
                        if (document.getElementById("f_text").value === ""){
                            document.getElementById("submit").style.display = "none"
                        }
                        else{
                            document.getElementById("submit").style.display = "block"
                        }
                    })

                    feed_text.addEventListener("keydown", function(event){
                    if (event.key === "Enter" && !event.shiftKey){
                        event.preventDefault()
                        submit.click()
                        }
                    })

                    submit.addEventListener("click", function(){
                        fbbar.remove()

                        fetch("/feedback",{
                            method: "POST",
                            headers: {"Content-Type":"application/json"},
                            body: JSON.stringify({"feedback" : feed_text.value, "history_id" : currentHistoryId})
                        })
                    })
                })
            }).catch(function(){
                isloading = false
            })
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
        loadsessions() 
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
                document.getElementById("full-username").textContent = data["username"]
                document.getElementById("login-screen").style.display = "none" //hide it
                document.getElementById("main-screen").style.display = "block" //show it 
                document.getElementById("profile-initial").textContent = data["username"][0].toUpperCase()
                document.getElementById("welcome-username").textContent = "Hello, " + data["username"] + "!"
                loadsessions()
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
                document.getElementById("full-username").textContent = data["username"]
                document.getElementById("login-screen").style.display = "none" //hide it
                document.getElementById("main-screen").style.display = "block" //show it 
                document.getElementById("profile-initial").textContent = data["username"][0].toUpperCase()
                document.getElementById("welcome-username").textContent = "Hello, " + data["username"] + "!"
                loadsessions()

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
    fetch("/logout")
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

        }
    })
})

document.getElementById("sidebar-toggle").addEventListener("click", function(){
    document.querySelector(".side-panel").classList.toggle("expanded") 
})

document.getElementById("new-chat-wrapper").addEventListener("click", function(){
    if (document.getElementById("chat-window").children.length > 0){
            currentSessionId = null
            document.getElementById("new-chat-content").style.display = "block"
            document.getElementById("session-title").textContent = ""
            document.getElementById("chat-window").style.display = "none"
            document.getElementById("chat-window").innerHTML = ""
            document.getElementById("input-bar").style.display = "block"

           // loadsessions()
    }
})

document.getElementById("new-chat-plus-icon").addEventListener("click",function(){
    document.getElementById("input-files").click() //opens ths file input window
})

document.getElementById("input-files").addEventListener("change", function(){
    f = new FormData()
    for (let i = 0; i < this.files.length; i++){
    f.append("files", this.files[i])
    }

    document.getElementById("file-chips").style.display = "flex"
    let upding = document.createElement("div")
    upding.className = "uploading..."
    upding.textContent = "Uploading..."
    document.getElementById("file-chips").appendChild(upding)



    fetch("/upload", {
        method: "POST",
        body: f
    }).then(function(response){
        return response.json()
    }).then(function(data){
        upding.remove()
        if (data["accepted_names"].length === 0){
            document.getElementById("file-chips").style.display = "none" 
            return 
        }
        else{
            document.getElementById("send-button").style.display = "block"
            document.getElementById("file-chips").style.display = "flex"
            data["accepted_names"].forEach(function(filename){
                element = document.createElement("div")
                element.textContent = filename
                document.getElementById("file-chips").appendChild(element)
            })
        }

        if (data["rejected_names"].length > 0){
            toast = document.createElement("div")
            toast.className = "rejected_toast"
            document.body.appendChild(toast)
            data["rejected_names"].forEach(function(filename){
                element = document.createElement("div")
                element.textContent = filename
                toast.appendChild(element)

            setTimeout(() => toast.remove(), 3000) 
            })
        }
    })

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

document.getElementById("speak-icon").addEventListener("click", function(){
    fetch("/speak")
    .then(function(response){
        if (response.ok){
            return response.blob()
        }
    })
    .then(function(blob){
        if (blob){
            if (currentAudio){
                currentAudio.pause()
            }
            let url = URL.createObjectURL(blob)
            let audio = new Audio(url)
            currentAudio = audio
            audio.play()
        }
    })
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


document.getElementById("session-title").addEventListener("click", function(){
    oldText = document.getElementById("session-title").textContent
    document.getElementById("session-title").setAttribute("contenteditable", "true")
})

document.getElementById("session-title").addEventListener("blur", function(){
    new_text = document.getElementById("session-title").textContent
    
    if (oldText != new_text){
        fetch("/update_session_name", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({"session_id" : currentSessionId, "session_name" : document.getElementById("session-title").textContent })
        }).then(function(response){
            return response.json()
        }).then(function(data){
            if (data["success"] === true){
                loadsessions()
            }
        })
    }
    document.getElementById("session-title").setAttribute("contenteditable", "false")
    })

document.getElementById("session-title").addEventListener("keydown", function(event){
    if (event.key === "Enter"){
        event.preventDefault()
        document.getElementById("session-title").blur()
    }
})