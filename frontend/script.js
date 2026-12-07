
// Store the selected interview file
let selectedFile = null;

// Store the temporary media preview URL
let previewURL = null;

// Get navigation buttons and pages
const navItems = document.querySelectorAll(".nav-item");
const pages = document.querySelectorAll(".page");

const pageTitle = document.getElementById("pageTitle");

// Switch between dashboard pages
function showPage(pageId) {

    // Hide all pages
    pages.forEach(page => {
        page.classList.remove("active");
    });

    // Remove active navigation styles
    navItems.forEach(item => {
        item.classList.remove("active");
    });

    // Display the selected page
    document.getElementById(pageId)
        .classList.add("active");

    // Find the selected navigation button
    const activeItem = document.querySelector(
        `[data-page="${pageId}"]`
    );

    // Highlight the selected navigation button
    if (activeItem) {

        activeItem.classList.add("active");

        pageTitle.textContent =
            activeItem.textContent.trim();
    }
}

// Add navigation click events
navItems.forEach(item => {

    item.addEventListener("click", () => {

        showPage(item.dataset.page);

    });

});

// Dashboard upload button
document.getElementById("startUpload")
    .addEventListener("click", () => {

        showPage("upload");

    });


// Dark and light mode
const themeToggle = document.getElementById("themeToggle");

// Load saved theme
const savedTheme = localStorage.getItem("theme");

if (savedTheme === "light") {

    document.body.classList.add("light-mode");

    themeToggle.textContent = "Dark Mode";
}

// Toggle application theme
themeToggle.addEventListener("click", () => {

    document.body.classList.toggle("light-mode");

    const isLight = document.body.classList
        .contains("light-mode");

    themeToggle.textContent = isLight
        ? "Dark Mode"
        : "Light Mode";

    // Save the selected theme
    localStorage.setItem(
        "theme",
        isLight ? "light" : "dark"
    );

});


// Get upload elements
const videoInput = document.getElementById("videoInput");
const dropZone = document.getElementById("dropZone");
const fileDetails = document.getElementById("fileDetails");
const fileName = document.getElementById("fileName");
const fileSize = document.getElementById("fileSize");
const videoPreview = document.getElementById("videoPreview");
const audioPreview = document.getElementById("audioPreview");
const analyzeButton = document.getElementById("analyzeButton");
const uploadStatus = document.getElementById("uploadStatus");

// Supported file formats
const allowedExtensions = [
    "mp4",
    "mov",
    "avi",
    "mkv",
    "webm",
    "mp3",
    "wav",
    "m4a"
];

// Open file selection window
document.getElementById("chooseFile")
    .addEventListener("click", () => {

        videoInput.click();

    });

// Handle file selection
videoInput.addEventListener("change", event => {

    const file = event.target.files[0];

    if (file) {
        handleFile(file);
    }

});

// Release previous media preview
function clearPreview() {

    videoPreview.pause();
    audioPreview.pause();

    videoPreview.removeAttribute("src");
    audioPreview.removeAttribute("src");

    videoPreview.load();
    audioPreview.load();

    videoPreview.classList.add("hidden");
    audioPreview.classList.add("hidden");

    if (previewURL) {

        URL.revokeObjectURL(previewURL);

        previewURL = null;
    }
}

// Validate and display the selected file
function handleFile(file) {

    // Get file extension
    const extension = file.name
        .split(".")
        .pop()
        .toLowerCase();

    // Validate file format
    if (!allowedExtensions.includes(extension)) {

        uploadStatus.textContent =
            "Unsupported file format.";

        videoInput.value = "";

        return;
    }

    // Validate empty files
    if (file.size === 0) {

        uploadStatus.textContent =
            "The selected file is empty.";

        videoInput.value = "";

        return;
    }

    // Remove previous preview
    clearPreview();

    // Save selected file
    selectedFile = file;

    // Display filename
    fileName.textContent = file.name;

    // Calculate file size in MB
    const sizeInMB = file.size / (1024 * 1024);

    fileSize.textContent =
        `File size: ${sizeInMB.toFixed(2)} MB`;

    // Display file details
    fileDetails.classList.remove("hidden");

    // Generate local preview URL
    previewURL = URL.createObjectURL(file);

    // Check if file is audio
    const isAudio = [
        "mp3", "wav", "m4a"
    ].includes(extension);

    // Display audio or video preview
    if (isAudio) {

        audioPreview.src = previewURL;

        audioPreview.classList.remove("hidden");

    } else {

        videoPreview.src = previewURL;

        videoPreview.classList.remove("hidden");
    }

    // Enable analysis button
    analyzeButton.disabled = false;

    uploadStatus.textContent =
        "File selected successfully.";

}

// Handle unsupported browser media formats
videoPreview.addEventListener("error", () => {

    if (selectedFile && videoPreview.getAttribute("src")) {

        uploadStatus.textContent =
            "File selected. Browser preview is unavailable for this format.";

    }

});

audioPreview.addEventListener("error", () => {

    if (selectedFile && audioPreview.getAttribute("src")) {

        uploadStatus.textContent =
            "File selected. Browser audio preview is unavailable.";

    }

});


// Drag and drop functionality
dropZone.addEventListener("dragover", event => {

    event.preventDefault();

    dropZone.classList.add("dragover");

});

dropZone.addEventListener("dragleave", () => {

    dropZone.classList.remove("dragover");

});

dropZone.addEventListener("drop", event => {

    event.preventDefault();

    dropZone.classList.remove("dragover");

    const file = event.dataTransfer.files[0];

    if (file) {
        handleFile(file);
    }

});


// Remove selected file
document.getElementById("removeFile")
    .addEventListener("click", () => {

        clearPreview();

        selectedFile = null;

        videoInput.value = "";

        fileDetails.classList.add("hidden");

        analyzeButton.disabled = true;

        uploadStatus.textContent = "";

    });



// Connect Analyze Interview button to backend
analyzeButton.addEventListener("click", async () => {

    if (!selectedFile) {
        uploadStatus.textContent =
            "Please select an interview recording.";
        return;
    }

    // Disable button while processing
    analyzeButton.disabled = true;
    analyzeButton.textContent = "Analyzing...";

    uploadStatus.textContent =
        "Processing interview. Please wait...";

    // Prepare interview data
    const formData = new FormData();

    formData.append("file", selectedFile);

    formData.append(
        "candidate_name",
        document.getElementById("candidateName").value
    );

    formData.append(
        "company_name",
        document.getElementById("companyName").value
    );

    formData.append(
        "job_role",
        document.getElementById("jobRole").value
    );

    formData.append(
        "interview_date",
        document.getElementById("interviewDate").value
    );

    formData.append(
        "whisper_model",
        document.getElementById("whisperModel").value
    );

    formData.append(
        "language_model",
        document.getElementById("languageModel").value
    );

    try {

        // Send video to the FastAPI backend
        const response = await fetch(
            "http://127.0.0.1:8000/analyze",
            {
                method: "POST",
                body: formData
            }
        );

        const data = await response.json();

        // Check backend response
        if (!response.ok) {
            throw new Error(
                JSON.stringify(data.detail || "Analysis failed")
            );
        }

        console.log("Analysis results:", data);

        // Display interview transcript
        document.getElementById("transcriptText").value =
            data.transcript;

        // Get question container
        const questionList =
            document.getElementById("questionList");

        questionList.innerHTML = "";

        questionList.classList.remove("empty-state");

        // Display extracted questions
        data.questions.forEach((item, index) => {

            const card = document.createElement("div");

            card.className = "question-card";

            const heading = document.createElement("h3");

            heading.textContent =
                `${index + 1}. ${item.question}`;

            const details = document.createElement("p");

            details.textContent =
                `Category: ${item.category} | Time: ${item.timestamp}`;

            card.appendChild(heading);
            card.appendChild(details);

            questionList.appendChild(card);
        });

        if (data.questions.length === 0) {
            questionList.textContent =
                "No interview questions detected.";
            questionList.classList.add("empty-state");
        }

        // Update dashboard statistics
        document.getElementById("totalInterviews")
            .textContent = 1;

        document.getElementById("totalQuestions")
            .textContent = data.statistics.total_questions;

        document.getElementById("technicalQuestions")
            .textContent = data.statistics.technical_questions;

        document.getElementById("behavioralQuestions")
            .textContent = data.statistics.behavioral_questions;

        // Display success message
        uploadStatus.textContent =
            "Interview analyzed successfully!";

        // Open interview questions page
        showPage("questions");

    } catch (error) {

        console.error("Analysis error:", error);

        uploadStatus.textContent =
            "Error: " + error.message;

    } finally {

        analyzeButton.disabled = !selectedFile;

        analyzeButton.textContent = "Analyze Interview";
    }

});



// Copy extracted questions
document.getElementById("copyQuestions")
    .addEventListener("click", async () => {

        const questionList =
            document.getElementById("questionList");

        if (questionList.classList.contains("empty-state")) {

            alert("No questions available to copy.");

            return;
        }

        try {

            await navigator.clipboard.writeText(
                questionList.innerText
            );

            alert("Questions copied successfully.");

        } catch {

            alert("Unable to copy questions.");

        }

    });


// Copy transcript
document.getElementById("copyTranscript")
    .addEventListener("click", async () => {

        const transcript = document
            .getElementById("transcriptText")
            .value;

        if (!transcript.trim()) {

            alert("No transcript available.");

            return;
        }

        try {

            await navigator.clipboard.writeText(transcript);

            alert("Transcript copied successfully.");

        } catch {

            alert("Unable to copy transcript.");

        }

    });


// Load saved AI settings
const whisperModel = document.getElementById("whisperModel");
const languageModel = document.getElementById("languageModel");
const apiUrl = document.getElementById("apiUrl");

whisperModel.value =
    localStorage.getItem("whisperModel") || "small";

languageModel.value =
    localStorage.getItem("languageModel") || "qwen2.5:3b";

apiUrl.value =
    localStorage.getItem("apiUrl") || "http://127.0.0.1:8000";


// Save AI settings
document.getElementById("saveSettings")
    .addEventListener("click", () => {

        localStorage.setItem(
            "whisperModel",
            whisperModel.value
        );

        localStorage.setItem(
            "languageModel",
            languageModel.value
        );

        localStorage.setItem(
            "apiUrl",
            apiUrl.value.trim()
        );

        document.getElementById("settingsStatus")
            .textContent = "Settings saved successfully.";

    });


// Set today's date as default
const today = new Date();

const year = today.getFullYear();

const month = String(today.getMonth() + 1)
    .padStart(2, "0");

const day = String(today.getDate())
    .padStart(2, "0");

document.getElementById("interviewDate").value =
    `${year}-${month}-${day}`;


// Confirm frontend initialization
console.log("AI Interview Analyzer frontend loaded successfully.");
