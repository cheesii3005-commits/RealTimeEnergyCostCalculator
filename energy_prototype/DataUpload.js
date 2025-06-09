
//JavaScript for demonstration
const fileInput = document.getElementById('file-upload');
const dropArea = document.getElementById('dropArea');
const fileInfo = document.getElementById('fileInfo');
const fileName = document.getElementById('fileName');
const fileSize = document.getElementById('fileSize');
const errorMessage = document.getElementById('errorMessage');
const nextBtn = document.getElementById('nextBtn');
const cancelBtn = document.getElementById('cancelBtn');

// Handle file selection
fileInput.addEventListener('change', function (e) {
    handleFile(e.target.files[0]);
});

// Prevent default drag behaviors
['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
    dropArea.addEventListener(eventName, preventDefaults, false);
});

function preventDefaults(e) {
    e.preventDefault();
    e.stopPropagation();
}

// Highlight drop area when item is dragged over it
['dragenter', 'dragover'].forEach(eventName => {
    dropArea.addEventListener(eventName, highlight, false);
});

['dragleave', 'drop'].forEach(eventName => {
    dropArea.addEventListener(eventName, unhighlight, false);
});

function highlight() {
    dropArea.style.borderColor = '#0084ff';
    dropArea.style.backgroundColor = '#e6f3ff';
}

function unhighlight() {
    dropArea.style.borderColor = '#e0e0e0';
    dropArea.style.backgroundColor = '#f9fbff';
}

// Handle dropped files
dropArea.addEventListener('drop', function (e) {
    const dt = e.dataTransfer;
    const file = dt.files[0];
    handleFile(file);
});

function handleFile(file) {
    // Reset error state
    errorMessage.style.display = 'none';

    if (!file) return;

    // Check if file type is valid
    const validTypes = ['.csv', '.xlsx', '.xls'];
    const fileExtension = '.' + file.name.split('.').pop().toLowerCase();

    if (!validTypes.includes(fileExtension)) {
        errorMessage.style.display = 'block';
        fileInfo.style.display = 'none';
        nextBtn.disabled = true;
        return;
    }

    // Update file info
    fileInfo.style.display = 'block';
    fileName.textContent = file.name;

    // Format file size
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    let i = 0;
    let fileSize_ = file.size;
    while (fileSize_ > 1024 && i < sizes.length - 1) {
        fileSize_ /= 1024;
        i++;
    }
    fileSize.textContent = `Size: ${fileSize_.toFixed(2)} ${sizes[i]}`;

    // Enable next button
    nextBtn.disabled = false;
}

// Handle cancel button
cancelBtn.addEventListener('click', function () {
    // Reset everything
    fileInput.value = '';
    fileInfo.style.display = 'none';
    errorMessage.style.display = 'none';
    nextBtn.disabled = true;
});

// Handle next button
nextBtn.addEventListener('click', function () {
    alert('Moving to Process Data step...');
});

// Make the browse text clickable
document.querySelector('.browse-btn').addEventListener('click', function (e) {
    e.stopPropagation();
    fileInput.click();
});
