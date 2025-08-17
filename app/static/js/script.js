document.addEventListener('DOMContentLoaded', async () => {

    const uploadForm = document.getElementById('upload-form');
    if (uploadForm) {
        uploadForm.addEventListener('submit', () => {
            document.getElementById('loader')?.classList.remove('hidden');
            document.getElementById('generate-btn')?.setAttribute('disabled', 'true');
        });

        const imageInputContainer = document.getElementById('image-input-container');
        const topicInputContainer = document.getElementById('topic-input-container');
        const syllabusImageInput = document.getElementById('syllabus-image-input');
        const topicNameInput = document.getElementById('topic-name-input');

        document.querySelectorAll('input[name="generation_type"]').forEach(radio => {
            radio.addEventListener('change', (event) => {
                if (event.target.value === 'image') {
                    imageInputContainer.classList.remove('hidden');
                    topicInputContainer.classList.add('hidden');
                    syllabusImageInput.required = true;
                    topicNameInput.required = false;
                } else {
                    imageInputContainer.classList.add('hidden');
                    topicInputContainer.classList.remove('hidden');
                    syllabusImageInput.required = false;
                    topicNameInput.required = true;
                }
            });
        });
        // Set initial state
        document.querySelector('input[name="generation_type"]:checked').dispatchEvent(new Event('change'));
    }

    // --- Logic for the Roadmap View Page (roadmap_view.html) ---
    const roadmapContainer = document.querySelector('.roadmap-container');
    if (!roadmapContainer) return;

    const roadmapId = roadmapContainer.dataset.roadmapId;

    // Helper: escape HTML to prevent XSS
    function escapeHTML(str) {
        const p = document.createElement('p');
        p.textContent = str;
        return p.innerHTML;
    }

    // --- Render checklist ---
    function renderChecklist(container, items, subtopicName, todoStatus = {}) {
        if (!items || !items.length) {
            container.innerHTML = '<p>No checklist items could be generated.</p>';
            return;
        }

        let html = '<ul class="checklist">';
        items.forEach((item, index) => {
            const taskId = `task-${subtopicName}-${index}`.replace(/\s+/g, '-');
            const isChecked = todoStatus[`${subtopicName}-${index}`] ? 'checked' : '';
            const isCompletedClass = isChecked ? 'completed' : '';
            html += `
                <li class="checklist-item ${isCompletedClass}">
                    <input type="checkbox" id="${taskId}"
                           data-task-index="${index}"
                           data-subtopic-name="${subtopicName}"
                           ${isChecked}>
                    <label for="${taskId}">${escapeHTML(item)}</label>
                </li>
            `;
        });
        html += '</ul>';
        container.innerHTML = html;
    }
    
    // --- Load previously saved checklists ---
    async function loadAndRenderSavedChecklists() {
        try {
            const response = await fetch(`/api/roadmap/${roadmapId}/checklists`);
            if (!response.ok) throw new Error('Failed to load checklists');

            const savedChecklists = await response.json();
            Object.entries(savedChecklists).forEach(([subtopicName, checklistData]) => {
                const safeSubtopicName = subtopicName.replace(/\s+/g, '-');
                const container = document.querySelector(`[data-checklist-id="checklist-${safeSubtopicName}"]`);
                if (container) {
                    renderChecklist(container, checklistData.items, subtopicName, checklistData.todo_status || {});
                }
            });
        } catch (error) {
            console.error("Error loading checklists:", error);
        }
    }
    
    await loadAndRenderSavedChecklists();


    // --- Generate checklist on button click ---
    roadmapContainer.addEventListener('click', async (event) => {
        if (event.target.classList.contains('btn-generate-checklist')) {
            const button = event.target;
            button.disabled = true;
            const videoUrl = button.dataset.videoUrl;
            const subtopicName = button.dataset.subtopicName;
            const checklistContent = button.parentElement.querySelector('.checklist-content');

            checklistContent.innerHTML = '<div class="spinner"></div><p>Generating checklist...</p>';

            try {
                const response = await fetch('/api/generate_checklist', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        video_url: videoUrl,
                        subtopic_name: subtopicName,
                        roadmap_id: roadmapId
                    })
                });

                const data = await response.json();
                if (response.ok) {
                    renderChecklist(checklistContent, data.checklist, subtopicName);
                } else {
                    throw new Error(data.error || 'Failed to generate checklist');
                }
            } catch (error) {
                console.error('Error:', error);
                checklistContent.innerHTML = `<p class="flash flash-danger">${error.message}</p>`;
            }
        }
    });

    // --- Save checkbox state to backend (and update UI immediately) ---
    roadmapContainer.addEventListener('change', async (event) => {
        if (event.target.matches('input[type="checkbox"]')) {
            const checkbox = event.target;
            const subtopicName = checkbox.dataset.subtopicName;
            const taskIndex = checkbox.dataset.taskIndex;
            const isCompleted = checkbox.checked;

            checkbox.closest('.checklist-item').classList.toggle('completed', isCompleted);

            try {
                const response = await fetch('/api/update_todo', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        roadmap_id: roadmapId,
                        subtopic_name: subtopicName,
                        task_index: parseInt(taskIndex),
                        is_completed: isCompleted
                    })
                });
                if (!response.ok) {
                    throw new Error('Failed to save progress');
                }
            } catch (error) {
                console.error("Error updating todo:", error);
                // Revert visual change on error
                checkbox.checked = !isCompleted;
                checkbox.closest('.checklist-item').classList.toggle('completed', !isCompleted);
                alert('Could not save your progress. Please check your connection.');
            }
        }
    });
});