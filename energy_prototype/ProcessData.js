
        // Variables to store user inputs
        let selectedProvider = '';
        let startDateValue = '';
        let endDateValue = '';
        let userNameValue = '';

        // Provider selection
        const providerOptions = document.querySelectorAll('.provider-option');
        const otherProviderInput = document.getElementById('otherProviderInput');
        const providerNameInput = document.getElementById('providerName');
        const nextToStep2Button = document.getElementById('nextToStep2');

        providerOptions.forEach(option => {
            option.addEventListener('click', function () {
                // Remove selected class from all options
                providerOptions.forEach(opt => opt.classList.remove('selected'));

                // Add selected class to clicked option
                this.classList.add('selected');

                // Get provider name
                selectedProvider = this.getAttribute('data-provider');

                // Show/hide other provider input
                if (selectedProvider === 'Other') {
                    otherProviderInput.style.display = 'block';
                    nextToStep2Button.disabled = providerNameInput.value.trim() === '';
                } else {
                    otherProviderInput.style.display = 'none';
                    nextToStep2Button.disabled = false;
                }
            });
        });

        // Other provider input
        providerNameInput.addEventListener('input', function () {
            selectedProvider = this.value.trim();
            nextToStep2Button.disabled = selectedProvider === '';
        });

        // Date inputs
        const startDateInput = document.getElementById('startDate');
        const endDateInput = document.getElementById('endDate');
        const nextToStep3Button = document.getElementById('nextToStep3');
        const nextToStep4Button = document.getElementById('nextToStep4');

        startDateInput.addEventListener('change', function () {
            startDateValue = this.value;
            nextToStep3Button.disabled = startDateValue === '';

            // Set min date for end date
            endDateInput.min = startDateValue;
        });

        endDateInput.addEventListener('change', function () {
            endDateValue = this.value;
            nextToStep4Button.disabled = endDateValue === '';
        });

        // User name input
        const userNameInput = document.getElementById('userName');
        const calculateCostsButton = document.getElementById('calculateCosts');

        userNameInput.addEventListener('input', function () {
            userNameValue = this.value.trim();
            calculateCostsButton.disabled = userNameValue === '';
        });

        // Navigation between steps
        const steps = document.querySelectorAll('.form-step');

        function goToStep(stepNumber) {
            steps.forEach(step => step.classList.remove('active'));
            document.getElementById('step' + stepNumber).classList.add('active');
        }

        document.getElementById('nextToStep2').addEventListener('click', () => goToStep(2));
        document.getElementById('backToStep1').addEventListener('click', () => goToStep(1));
        document.getElementById('nextToStep3').addEventListener('click', () => goToStep(3));
        document.getElementById('backToStep2').addEventListener('click', () => goToStep(2));
        document.getElementById('nextToStep4').addEventListener('click', () => goToStep(4));
        document.getElementById('backToStep3').addEventListener('click', () => goToStep(3));

        // Calculate costs
        document.getElementById('calculateCosts').addEventListener('click', function () {
            // Show loading state
            steps.forEach(step => step.classList.remove('active'));
            document.getElementById('loadingStep').classList.add('active');

            // Simulate calculation delay
            setTimeout(() => {
                // Update results
                document.getElementById('resultUserName').textContent = userNameValue;
                document.getElementById('resultName').textContent = userNameValue;
                document.getElementById('resultProvider').textContent = selectedProvider === 'Other' ? providerNameInput.value : selectedProvider;

                // Format dates for display
                const startDate = new Date(startDateValue);
                const endDate = new Date(endDateValue);
                const formattedStartDate = startDate.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
                const formattedEndDate = endDate.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
                document.getElementById('resultPeriod').textContent = `${formattedStartDate} - ${formattedEndDate}`;

                // Calculate mock results based on date range
                const daysDiff = Math.floor((endDate - startDate) / (1000 * 60 * 60 * 24)) + 1;
                const usage = Math.round(daysDiff * 10.8); // Approx 10.8 kWh per day
                const unitPrice = 0.28; // $0.28 per kWh
                const charges = usage * unitPrice;
                const lossFactor = 1.06;
                const totalExGST = charges * lossFactor;
                const total = totalExGST * 1.1; // Adding 10% GST

                // Update result values
                document.getElementById('resultUsage').textContent = `${usage} kWh`;
                document.getElementById('resultUnitPrice').textContent = `$${unitPrice.toFixed(2)}/kWh`;
                document.getElementById('resultCharges').textContent = `$${charges.toFixed(2)}`;
                document.getElementById('resultLossFactor').textContent = lossFactor.toFixed(2);
                document.getElementById('resultExGST').textContent = `$${totalExGST.toFixed(2)}`;
                document.getElementById('resultTotal').textContent = `$${total.toFixed(2)}`;

                // Show results
                steps.forEach(step => step.classList.remove('active'));
                document.getElementById('resultsStep').classList.add('active');
            }, 1500);
        });

        // Recalculate button
        document.getElementById('recalculate').addEventListener('click', function () {
            goToStep(1);
        });

        // Set today's date as the default for date inputs
        const today = new Date();
        const oneMonthAgo = new Date();
        oneMonthAgo.setMonth(today.getMonth() - 1);

        const formatDateForInput = (date) => {
            const year = date.getFullYear();
            const month = String(date.getMonth() + 1).padStart(2, '0');
            const day = String(date.getDate()).padStart(2, '0');
            return `${year}-${month}-${day}`;
        };

        startDateInput.value = formatDateForInput(oneMonthAgo);
        endDateInput.value = formatDateForInput(today);
        startDateInput.max = formatDateForInput(today);
        endDateInput.max = formatDateForInput(today);

        // Initialize
        startDateValue = startDateInput.value;
        endDateValue = endDateInput.value;
        nextToStep3Button.disabled = false;
        nextToStep4Button.disabled = false;
  