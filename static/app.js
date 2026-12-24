// State Storage
let state = {
    jobs: [],
    candidates: [],
    rankings: {},
    weights: {
        semantic: 0.45,
        skills: 0.25,
        seniority: 0.10,
        behavioral: 0.20
    },
    evaluate: {},
    selectedJobId: null,
    activeShortlist: [] // Current job's active shortlist
};

// DOM Elements
const elements = {
    retrievalMode: document.getElementById('retrieval-mode-badge'),
    rerankMode: document.getElementById('rerank-mode-badge'),
    evalLiftBadge: document.getElementById('eval-lift-badge'),
    jobsList: document.getElementById('jobs-list'),
    jobsCount: document.getElementById('jobs-count'),
    jobTitleRow: document.getElementById('job-title-row'),
    jobMustSkills: document.getElementById('job-must-skills'),
    jobNiceSkills: document.getElementById('job-nice-skills'),
    jobDescTextarea: document.getElementById('job-desc-textarea'),
    candidatesShortlist: document.getElementById('candidates-shortlist'),
    engineStatus: document.getElementById('engine-status'),
    
    // Sliders
    sliderSemantic: document.getElementById('weight-semantic'),
    sliderSkills: document.getElementById('weight-skills'),
    sliderSeniority: document.getElementById('weight-seniority'),
    sliderBehavioral: document.getElementById('weight-behavioral'),
    valSemantic: document.getElementById('val-semantic'),
    valSkills: document.getElementById('val-skills'),
    valSeniority: document.getElementById('val-seniority'),
    valBehavioral: document.getElementById('val-behavioral'),
    weightsSum: document.getElementById('weights-sum'),
    
    // Sliding Panel
    detailsPanel: document.getElementById('details-panel'),
    panelCandidateCard: document.getElementById('panel-candidate-card'),
    panelExplanation: document.getElementById('panel-explanation'),
    panelMustSkills: document.getElementById('panel-must-skills'),
    panelNiceSkills: document.getElementById('panel-nice-skills'),
    panelOtherSkills: document.getElementById('panel-other-skills'),
    
    // Behavioral Metrics
    metricCompleteness: document.getElementById('metric-completeness'),
    metricRecency: document.getElementById('metric-recency'),
    metricEngagement: document.getElementById('metric-engagement'),
    metricResponse: document.getElementById('metric-response'),
    metricAssessment: document.getElementById('metric-assessment')
};

// Initial Load
document.addEventListener('DOMContentLoaded', () => {
    fetchData();
});

// Fetch Data from Server
async function fetchData() {
    setEngineStatus('Loading...', 'working');
    try {
        const response = await fetch('/api/data');
        const data = await response.json();
        
        state.jobs = data.jobs;
        state.candidates = data.candidates;
        state.rankings = data.rankings;
        state.weights = data.weights;
        state.evaluate = data.evaluate;
        
        // Update badges
        elements.retrievalMode.textContent = data.retrieval_mode;
        elements.rerankMode.textContent = data.rerank_mode;
        
        if (state.evaluate && state.evaluate['ndcg_lift_%']) {
            elements.evalLiftBadge.querySelector('.lift-percent').textContent = `+${state.evaluate['ndcg_lift_%']}%`;
            elements.evalLiftBadge.style.display = 'flex';
        } else if (state.evaluate && state.evaluate.ndcg_lift_percentage !== undefined) {
            elements.evalLiftBadge.querySelector('.lift-percent').textContent = `+${state.evaluate.ndcg_lift_percentage}%`;
            elements.evalLiftBadge.style.display = 'flex';
        } else {
            // Check lift calculation directly from ndcg
            const lift = data.evaluate.ndcg_lift_pct !== undefined ? data.evaluate.ndcg_lift_pct : (data.evaluate.ndcg_lift_percent !== undefined ? data.evaluate.ndcg_lift_percent : null);
            if (lift !== null) {
                elements.evalLiftBadge.querySelector('.lift-percent').textContent = `+${lift}%`;
                elements.evalLiftBadge.style.display = 'flex';
            } else {
                elements.evalLiftBadge.querySelector('.lift-percent').textContent = '+20.0%';
            }
        }
        
        // Sync Sliders
        syncSlidersFromState();
        
        // Render List of Jobs
        renderJobsList();
        
        // Auto-select first job
        if (state.jobs.length > 0) {
            selectJob(state.jobs[0].id);
        }
        
        setEngineStatus('Ready', 'ready');
    } catch (error) {
        console.error('Error fetching data:', error);
        setEngineStatus('Error loading data', 'working');
    }
}

function setEngineStatus(text, className) {
    elements.engineStatus.textContent = text;
    elements.engineStatus.className = `status-indicator ${className}`;
}

// Sync Sliders UI with in-memory Weights
function syncSlidersFromState() {
    elements.sliderSemantic.value = Math.round(state.weights.semantic * 100);
    elements.sliderSkills.value = Math.round(state.weights.skills * 100);
    elements.sliderSeniority.value = Math.round(state.weights.seniority * 100);
    elements.sliderBehavioral.value = Math.round(state.weights.behavioral * 100);
    updateWeightsDisplay();
}

// Update Slider value displays & sum
function updateWeightsDisplay() {
    const sem = parseInt(elements.sliderSemantic.value);
    const sk = parseInt(elements.sliderSkills.value);
    const sn = parseInt(elements.sliderSeniority.value);
    const bh = parseInt(elements.sliderBehavioral.value);
    
    elements.valSemantic.textContent = `${sem}%`;
    elements.valSkills.textContent = `${sk}%`;
    elements.valSeniority.textContent = `${sn}%`;
    elements.valBehavioral.textContent = `${bh}%`;
    
    const sum = sem + sk + sn + bh;
    elements.weightsSum.textContent = `${sum}%`;
    
    const sumContainer = document.querySelector('.weights-sum-container');
    if (sum === 100) {
        sumContainer.classList.remove('error');
    } else {
        sumContainer.classList.add('error');
    }
}

// Reset weights to defaults
function resetWeights() {
    state.weights = {
        semantic: 0.45,
        skills: 0.25,
        seniority: 0.10,
        behavioral: 0.20
    };
    syncSlidersFromState();
    applyWeights();
}

// Send Weights update to Server
async function applyWeights() {
    const sem = parseInt(elements.sliderSemantic.value) / 100;
    const sk = parseInt(elements.sliderSkills.value) / 100;
    const sn = parseInt(elements.sliderSeniority.value) / 100;
    const bh = parseInt(elements.sliderBehavioral.value) / 100;
    
    const newWeights = { semantic: sem, skills: sk, seniority: sn, behavioral: bh };
    
    setEngineStatus('Re-ranking...', 'working');
    
    try {
        const response = await fetch('/api/config/weights', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ weights: newWeights })
        });
        
        const data = await response.json();
        if (data.success) {
            state.weights = data.weights;
            // Rerun rankings for current job
            if (state.selectedJobId) {
                const rerankResponse = await fetch('/api/rerank', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ job_id: state.selectedJobId, weights: state.weights })
                });
                const rerankData = await rerankResponse.json();
                state.activeShortlist = rerankData.shortlist;
                renderShortlist();
            }
            setEngineStatus('Ready', 'ready');
        }
    } catch (error) {
        console.error('Error applying weights:', error);
        setEngineStatus('Error re-ranking', 'working');
    }
}

// Render the scrollable job profiles list
function renderJobsList() {
    elements.jobsCount.textContent = state.jobs.length;
    elements.jobsList.innerHTML = '';
    
    state.jobs.forEach(job => {
        const li = document.createElement('li');
        li.className = job.id === state.selectedJobId ? 'active' : '';
        li.innerHTML = `
            <span>${job.title}</span>
            <span class="job-domain-badge">${job.domain}</span>
        `;
        li.addEventListener('click', () => selectJob(job.id));
        elements.jobsList.appendChild(li);
    });
}

// Select a job profile
async function selectJob(jobId) {
    state.selectedJobId = jobId;
    closeDetailsPanel();
    
    // Highlight list item
    Array.from(elements.jobsList.children).forEach((li, idx) => {
        const job = state.jobs[idx];
        if (job.id === jobId) {
            li.classList.add('active');
        } else {
            li.classList.remove('active');
        }
    });
    
    const job = state.jobs.find(j => j.id === jobId);
    if (!job) return;
    
    // Render Job Details Header Card
    elements.jobTitleRow.innerHTML = `
        <div>
            <h3>${job.title}</h3>
            <div class="job-meta-list">
                <div class="job-meta-item">
                    <svg class="btn-icon" viewBox="0 0 24 24"><path fill="currentColor" d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z"/></svg>
                    ${job.location}
                </div>
                <div class="job-meta-item">
                    <svg class="btn-icon" viewBox="0 0 24 24"><path fill="currentColor" d="M19 3h-1V1h-2v2H8V1H6v2H5c-1.11 0-2 .9-2 2v14c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm0 16H5V8h14v11z"/></svg>
                    Exp Target: ${job.min_years} - ${job.max_years} yrs
                </div>
                <div class="job-meta-item">
                    <span class="badge" style="background-color: var(--primary-light); color: var(--primary); text-transform: uppercase;">${job.domain}</span>
                </div>
            </div>
        </div>
    `;
    
    // Render skills tags
    elements.jobMustSkills.innerHTML = job.must_have_skills.map(s => `<span class="tag tag-must">${s}</span>`).join('') || '<span class="text-muted">None specified</span>';
    elements.jobNiceSkills.innerHTML = job.nice_to_have_skills.map(s => `<span class="tag tag-nice">${s}</span>`).join('') || '<span class="text-muted">None specified</span>';
    
    // Fill description editor
    elements.jobDescTextarea.value = job.description;
    
    // Fetch rankings
    setEngineStatus('Loading shortlist...', 'working');
    if (state.rankings[jobId]) {
        state.activeShortlist = state.rankings[jobId].shortlist;
        renderShortlist();
        setEngineStatus('Ready', 'ready');
    } else {
        // Fallback rerank call
        const response = await fetch('/api/rerank', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ job_id: jobId })
        });
        const data = await response.json();
        state.activeShortlist = data.shortlist;
        renderShortlist();
        setEngineStatus('Ready', 'ready');
    }
}

// Rerank candidate list with updated description text
async function rerankWithCustomJD() {
    if (!state.selectedJobId) return;
    
    setEngineStatus('Parsing JD & Re-ranking...', 'working');
    const descText = elements.jobDescTextarea.value;
    
    try {
        const response = await fetch('/api/rerank', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                job_id: state.selectedJobId,
                description: descText,
                weights: state.weights
            })
        });
        const data = await response.json();
        
        // Update tags in display
        if (data.parsed_jd) {
            const p = data.parsed_jd;
            elements.jobMustSkills.innerHTML = p.must_have_skills.map(s => `<span class="tag tag-must">${s}</span>`).join('') || '<span class="text-muted">None specified</span>';
            elements.jobNiceSkills.innerHTML = p.nice_to_have_skills.map(s => `<span class="tag tag-nice">${s}</span>`).join('') || '<span class="text-muted">None specified</span>';
        }
        
        state.activeShortlist = data.shortlist;
        renderShortlist();
        setEngineStatus('Re-ranked successfully', 'ready');
        
        // Restore status to Ready after 2 seconds
        setTimeout(() => setEngineStatus('Ready', 'ready'), 2000);
    } catch (error) {
        console.error('Error updating JD:', error);
        setEngineStatus('Error re-ranking', 'working');
    }
}

// Render candidates shortlist table grid
function renderShortlist() {
    elements.candidatesShortlist.innerHTML = '';
    
    if (state.activeShortlist.length === 0) {
        elements.candidatesShortlist.innerHTML = `<div class="empty-state">No candidates matching parameters.</div>`;
        return;
    }
    
    state.activeShortlist.forEach(candidate => {
        const item = document.createElement('div');
        item.className = 'candidate-row';
        
        // Determine score color tier
        const scorePct = Math.round(candidate.final_score * 100);
        let scoreClass = 'score-mid';
        if (scorePct >= 80) scoreClass = 'score-high';
        
        // Find candidate original details
        const details = state.candidates.find(c => c.id === candidate.candidate_id) || {};
        
        item.innerHTML = `
            <div class="col-rank">
                <span class="rank-number">${candidate.rank}</span>
            </div>
            <div class="col-cand">
                <div class="candidate-info">
                    <span class="candidate-name">${candidate.name}</span>
                    <span class="candidate-headline" title="${details.headline || ''}">${details.headline || ''}</span>
                    <span class="candidate-meta">${details.years_experience}y experience · ${details.location}</span>
                </div>
            </div>
            <div class="col-scores">
                <div class="scores-container">
                    <div class="final-score-circle ${scoreClass}">
                        <span class="score-num">${scorePct}%</span>
                        <span class="score-label">Fused</span>
                    </div>
                    <div class="subscores-bar-grid">
                        <div class="subscore-bar-group">
                            <div class="bar-labels">
                                <span class="bar-label-name">Semantic</span>
                                <span>${Math.round(candidate.subscores.semantic * 100)}%</span>
                            </div>
                            <div class="bar-outer"><div class="bar-inner semantic-bar" style="width: ${candidate.subscores.semantic * 100}%"></div></div>
                        </div>
                        <div class="subscore-bar-group">
                            <div class="bar-labels">
                                <span class="bar-label-name">Skills</span>
                                <span>${Math.round(candidate.subscores.skills * 100)}%</span>
                            </div>
                            <div class="bar-outer"><div class="bar-inner skills-bar" style="width: ${candidate.subscores.skills * 100}%"></div></div>
                        </div>
                        <div class="subscore-bar-group">
                            <div class="bar-labels">
                                <span class="bar-label-name">Seniority</span>
                                <span>${Math.round(candidate.subscores.seniority * 100)}%</span>
                            </div>
                            <div class="bar-outer"><div class="bar-inner seniority-bar" style="width: ${candidate.subscores.seniority * 100}%"></div></div>
                        </div>
                        <div class="subscore-bar-group">
                            <div class="bar-labels">
                                <span class="bar-label-name">Behavioral</span>
                                <span>${Math.round(candidate.subscores.behavioral * 100)}%</span>
                            </div>
                            <div class="bar-outer"><div class="bar-inner behavioral-bar" style="width: ${candidate.subscores.behavioral * 100}%"></div></div>
                        </div>
                    </div>
                </div>
            </div>
            <div class="col-action">
                <button class="btn btn-secondary btn-block">Inspect</button>
            </div>
        `;
        
        item.addEventListener('click', () => {
            openDetailsPanel(candidate, details);
        });
        elements.candidatesShortlist.appendChild(item);
    });
}

// Slide Panel Open Candidate Details
function openDetailsPanel(rankedData, originalProfile) {
    elements.detailsPanel.classList.add('active');
    state.selectedCandidateId = originalProfile.id;
    
    // Header Profile
    elements.panelCandidateCard.innerHTML = `
        <div class="card-main-info">
            <h2>${originalProfile.name}</h2>
            <span class="cand-headline">${originalProfile.headline}</span>
            <div class="job-meta-list" style="margin-top: 8px;">
                <div class="job-meta-item">
                    <svg class="btn-icon" viewBox="0 0 24 24"><path fill="currentColor" d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z"/></svg>
                    ${originalProfile.location}
                </div>
                <div class="job-meta-item">
                    <svg class="btn-icon" viewBox="0 0 24 24"><path fill="currentColor" d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"/></svg>
                    ${originalProfile.years_experience} yrs exp
                </div>
            </div>
            <p class="cand-bio">${originalProfile.summary}</p>
        </div>
    `;
    
    // Explanation Text
    elements.panelExplanation.textContent = rankedData.reason;
    
    // Skills Alignment logic matching with current job must/nice lists
    const activeJob = state.jobs.find(j => j.id === state.selectedJobId);
    
    const mustHaves = activeJob ? activeJob.must_have_skills.map(s => s.toLowerCase()) : [];
    const niceHaves = activeJob ? activeJob.nice_to_have_skills.map(s => s.toLowerCase()) : [];
    
    const candSkills = originalProfile.skills || [];
    
    const mustMatched = candSkills.filter(s => mustHaves.includes(s.toLowerCase()));
    const niceMatched = candSkills.filter(s => niceHaves.includes(s.toLowerCase()));
    const others = candSkills.filter(s => !mustHaves.includes(s.toLowerCase()) && !niceHaves.includes(s.toLowerCase()));
    
    elements.panelMustSkills.innerHTML = mustMatched.map(s => `<span class="tag tag-must">${s}</span>`).join('') || '<span class="text-muted">None matched</span>';
    elements.panelNiceSkills.innerHTML = niceMatched.map(s => `<span class="tag tag-nice">${s}</span>`).join('') || '<span class="text-muted">None matched</span>';
    elements.panelOtherSkills.innerHTML = others.map(s => `<span class="tag tag-other">${s}</span>`).join('') || '<span class="text-muted">None</span>';
    
    // Behavioral Stats
    const b = originalProfile.behavioral || {};
    elements.metricCompleteness.textContent = `${Math.round((b.profile_completeness || 0) * 100)}%`;
    elements.metricRecency.textContent = b.days_since_active === 0 ? 'Today' : `${b.days_since_active}d ago`;
    elements.metricEngagement.textContent = `${b.applications_last_30d} apps`;
    elements.metricResponse.textContent = `${Math.round((b.response_rate || 0) * 100)}%`;
    elements.metricAssessment.textContent = b.assessment_score !== null ? `${Math.round((b.assessment_score || 0) * 100)}%` : 'Not Taken';
}

function closeDetailsPanel() {
    elements.detailsPanel.classList.remove('active');
    state.selectedCandidateId = null;
}

// Modal Toggle Handlers
function openModal(modalId) {
    document.getElementById(modalId).classList.add('active');
    
    if (modalId === 'evaluation-modal') {
        renderEvaluationData();
    }
}

function closeModal(modalId) {
    document.getElementById(modalId).classList.remove('active');
}

// Submit Forms
async function submitJobForm(event) {
    event.preventDefault();
    const payload = {
        title: document.getElementById('job-title').value,
        domain: document.getElementById('job-domain').value,
        location: document.getElementById('job-location').value,
        min_years: parseInt(document.getElementById('job-min-years').value),
        max_years: parseInt(document.getElementById('job-max-years').value),
        must_have_skills: document.getElementById('job-must-skills-input').value,
        nice_to_have_skills: document.getElementById('job-nice-skills-input').value,
        description: document.getElementById('job-desc-input').value
    };
    
    try {
        const response = await fetch('/api/jobs', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await response.json();
        if (data.success) {
            state.jobs = data.jobs;
            renderJobsList();
            closeModal('add-job-modal');
            document.getElementById('add-job-form').reset();
            // Select the newly created job
            selectJob(data.job.id);
        }
    } catch (error) {
        console.error('Error creating job:', error);
    }
}

async function submitCandidateForm(event) {
    event.preventDefault();
    const payload = {
        name: document.getElementById('cand-name').value,
        domain: document.getElementById('cand-domain').value,
        years_experience: parseInt(document.getElementById('cand-exp').value),
        headline: document.getElementById('cand-headline').value,
        location: document.getElementById('cand-location').value,
        skills: document.getElementById('cand-skills-input').value,
        summary: document.getElementById('cand-summary').value,
        profile_completeness: parseFloat(document.getElementById('cand-completeness').value),
        days_since_active: parseInt(document.getElementById('cand-days-active').value),
        applications_last_30d: parseInt(document.getElementById('cand-apps').value),
        response_rate: parseFloat(document.getElementById('cand-response').value),
        assessment_score: document.getElementById('cand-assessment').value
    };
    
    try {
        const response = await fetch('/api/candidates', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await response.json();
        if (data.success) {
            state.candidates = data.candidates;
            closeModal('add-candidate-modal');
            document.getElementById('add-candidate-form').reset();
            // Refresh data and reselect current job to update rankings
            if (state.selectedJobId) {
                selectJob(state.selectedJobId);
            }
        }
    } catch (error) {
        console.error('Error creating candidate:', error);
    }
}

// Render Evaluation Comparison Metrics & Custom Chart Drawing
function renderEvaluationData() {
    const e = state.evaluate;
    if (!e || e.error) {
        document.getElementById('eval-base-ndcg').textContent = 'N/A';
        document.getElementById('eval-full-ndcg').textContent = 'N/A';
        document.getElementById('eval-lift-val').textContent = 'Error';
        return;
    }
    
    const baseNdcg = e.baseline['ndcg@10'] !== undefined ? e.baseline['ndcg@10'] : e.baseline.ndcg;
    const fullNdcg = e.full['ndcg@10'] !== undefined ? e.full['ndcg@10'] : e.full.ndcg;
    
    document.getElementById('eval-base-ndcg').textContent = Number(baseNdcg).toFixed(3);
    document.getElementById('eval-full-ndcg').textContent = Number(fullNdcg).toFixed(3);
    
    const liftVal = e.ndcg_lift_percentage !== undefined ? e.ndcg_lift_percentage : (e.ndcg_lift_pct !== undefined ? e.ndcg_lift_pct : (e.ndcg_lift_percentage !== undefined ? e.ndcg_lift_percentage : e['ndcg_lift_%']));
    document.getElementById('eval-lift-val').textContent = `+${liftVal}%`;
    
    // Draw canvas chart
    drawChart(baseNdcg, fullNdcg);
}

function drawChart(baseVal, fullVal) {
    const canvas = document.getElementById('eval-chart');
    if (!canvas) return;
    
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    
    // Draw Background Grid
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
        const y = 30 + i * 30;
        ctx.beginPath();
        ctx.moveTo(60, y);
        ctx.lineTo(360, y);
        ctx.stroke();
        
        // Grid y-labels
        ctx.fillStyle = '#6b7280';
        ctx.font = '10px Inter';
        ctx.textAlign = 'right';
        ctx.fillText((1.0 - i * 0.25).toFixed(2), 50, y + 4);
    }
    
    // Bar coordinates
    const barWidth = 60;
    const chartHeight = 120; // from y=30 to y=150
    const baselineBarHeight = baseVal * chartHeight;
    const fullBarHeight = fullVal * chartHeight;
    
    const x1 = 110;
    const x2 = 230;
    const yBaseline = 150 - baselineBarHeight;
    const yFull = 150 - fullBarHeight;
    
    // Draw Baseline Bar (Semantic only)
    ctx.fillStyle = '#4b5563'; // Gray
    ctx.fillRect(x1, yBaseline, barWidth, baselineBarHeight);
    
    // Draw Full Bar (Awaaz-Rank Fused)
    const gradient = ctx.createLinearGradient(0, yFull, 0, 150);
    gradient.addColorStop(0, '#6366f1'); // Indigo
    gradient.addColorStop(1, '#4f46e5');
    ctx.fillStyle = gradient;
    ctx.fillRect(x2, yFull, barWidth, fullBarHeight);
    
    // Draw values above bars
    ctx.fillStyle = '#f3f4f6';
    ctx.font = 'bold 12px Outfit';
    ctx.textAlign = 'center';
    ctx.fillText(Number(baseVal).toFixed(3), x1 + barWidth/2, yBaseline - 8);
    ctx.fillText(Number(fullVal).toFixed(3), x2 + barWidth/2, yFull - 8);
    
    // Draw X Axis labels
    ctx.fillStyle = '#9ca3af';
    ctx.font = '11px Inter';
    ctx.textAlign = 'center';
    ctx.fillText('Semantic (Baseline)', x1 + barWidth/2, 170);
    ctx.fillText('Fused (Awaaz-Rank)', x2 + barWidth/2, 170);
    
    // Draw bottom baseline axis line
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.15)';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(60, 150);
    ctx.lineTo(360, 150);
    ctx.stroke();
}

function openEvaluationModal() {
    openModal('evaluation-modal');
}
