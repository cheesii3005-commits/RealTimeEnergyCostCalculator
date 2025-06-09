document.addEventListener('DOMContentLoaded', function () {
    // Modal Elements
    const registrationModal = document.getElementById('registrationModal');
    const closeModal = document.querySelector('.close-modal');
    const registrationForm = document.getElementById('registrationForm');
    const loginForm = document.getElementById('loginForm');
    const switchToLogin = document.getElementById('switchToLogin');
    const switchToRegister = document.getElementById('switchToRegister');

    // Upload Data Links
    const uploadDataLinks = document.querySelectorAll('.upload-data-link');
    const startNowButtons = document.querySelectorAll('#startNowBtn, #heroStartNowBtn');

    // Fixed Header on Scroll
    window.addEventListener('scroll', function () {
        const header = document.querySelector('.header');
        if (window.scrollY > 10) {
            header.style.boxShadow = '0 4px 10px rgba(0, 0, 0, 0.1)';
        } else {
            header.style.boxShadow = '0 2px 10px rgba(0, 0, 0, 0.1)';
        }
    });

    // Handle Modal Display
    function openModal() {
        registrationModal.style.display = 'block';
        document.body.style.overflow = 'hidden'; // Prevent scrolling when modal is open
    }

    function closeModalFunction() {
        registrationModal.style.display = 'none';
        document.body.style.overflow = 'auto'; // Re-enable scrolling
    }

    // Switch between Login and Registration forms
    if (switchToLogin) {
        switchToLogin.addEventListener('click', function (e) {
            e.preventDefault();
            registrationForm.style.display = 'none';
            loginForm.style.display = 'block';
        });
    }

    if (switchToRegister) {
        switchToRegister.addEventListener('click', function (e) {
            e.preventDefault();
            loginForm.style.display = 'none';
            registrationForm.style.display = 'block';
        });
    }

    // Event Listeners for opening modal
    if (uploadDataLinks) {
        uploadDataLinks.forEach(link => {
            link.addEventListener('click', function (e) {
                e.preventDefault();
                openModal();
            });
        });
    }

    if (startNowButtons) {
        startNowButtons.forEach(button => {
            button.addEventListener('click', function (e) {
                e.preventDefault();
                openModal();
            });
        });
    }

    // Close modal when clicking the close button or outside the modal
    if (closeModal) {
        closeModal.addEventListener('click', closeModalFunction);
    }

    window.addEventListener('click', function (e) {
        if (e.target === registrationModal) {
            closeModalFunction();
        }
    });

    // Form submission handling
    if (registrationForm) {
        registrationForm.addEventListener('submit', function (e) {
            e.preventDefault();
            // Get form data
            const formData = new FormData(registrationForm);
            const userData = {
                name: formData.get('name'),
                email: formData.get('email'),
                password: formData.get('password')
            };

            // Here you would typically send the data to your server
            console.log('Registration data:', userData);

            // Show success message or redirect
            alert('Registration successful!');
            closeModalFunction();
        });
    }

    if (loginForm) {
        loginForm.addEventListener('submit', function (e) {
            e.preventDefault();
            // Get form data
            const formData = new FormData(loginForm);
            const loginData = {
                email: formData.get('login-email'),
                password: formData.get('login-password')
            };

            // Here you would typically verify credentials with your server
            console.log('Login data:', loginData);

            // Show success message or redirect
            alert('Login successful!');
            closeModalFunction();
        });
    }

    // Animated features section
    const featureItems = document.querySelectorAll('.feature-item');

    // Simple animation on scroll
    window.addEventListener('scroll', function () {
        featureItems.forEach(item => {
            const itemPosition = item.getBoundingClientRect().top;
            const screenPosition = window.innerHeight / 1.3;

            if (itemPosition < screenPosition) {
                item.classList.add('active');
            }
        });
    });

    // Initialize tooltips if using Bootstrap components
    if (typeof bootstrap !== 'undefined' && bootstrap.Tooltip) {
        const tooltipTriggerList = document.querySelectorAll('[data-bs-toggle="tooltip"]');
        const tooltipList = [...tooltipTriggerList].map(tooltipTriggerEl => new bootstrap.Tooltip(tooltipTriggerEl));
    }
});
