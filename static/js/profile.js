// Profile Page JavaScript - Interactive Features

class ProfileManager {
  constructor() {
    this.currentSection = 'profile';
    this.init();
  }

  init() {
    this.setupEventListeners();
    this.loadProfileData();
  }

  setupEventListeners() {
    // Navigation links
    const navLinks = document.querySelectorAll('.nav-link');
    navLinks.forEach(link => {
      link.addEventListener('click', (e) => {
        const section = link.getAttribute('data-section');
        if (section) {
          e.preventDefault();
          this.switchSection(section);
        } else if (link.hasAttribute('data-logout')) {
          e.preventDefault();
          this.logout();
        }
      });
    });

    // Edit profile button
    const editBtn = document.getElementById('editProfileBtn');
    if (editBtn) {
      editBtn.addEventListener('click', () => this.openModal('editModal'));
    }

    const cancelEditBtn = document.getElementById('cancelEditBtn');
    if (cancelEditBtn) {
      cancelEditBtn.addEventListener('click', () => this.closeModal('editModal'));
    }

    const cancelPasswordBtn = document.getElementById('cancelPasswordBtn');
    if (cancelPasswordBtn) {
      cancelPasswordBtn.addEventListener('click', () => this.closeModal('passwordModal'));
    }

    // Modal close buttons
    const closeButtons = document.querySelectorAll('.modal-close');
    closeButtons.forEach(btn => {
      btn.addEventListener('click', (e) => {
        const modal = e.target.closest('.modal');
        if (modal) {
          this.closeModal(modal.id);
        }
      });
    });

    // Modal background click
    const modals = document.querySelectorAll('.modal');
    modals.forEach(modal => {
      modal.addEventListener('click', (e) => {
        if (e.target === modal) {
          this.closeModal(modal.id);
        }
      });
    });

    // Form submissions
    const editForm = document.getElementById('editForm');
    if (editForm) {
      editForm.addEventListener('submit', (e) => this.handleEditProfile(e));
    }

    const passwordForm = document.getElementById('passwordForm');
    if (passwordForm) {
      passwordForm.addEventListener('submit', (e) => this.handleChangePassword(e));
    }

    // Toggle switches
    const toggles = document.querySelectorAll('.toggle-switch');
    toggles.forEach(toggle => {
      toggle.addEventListener('change', (e) => this.handleToggleChange(e));
    });

    // Danger action buttons
    const changePasswordBtn = document.querySelector('[data-action="change-password"]');
    if (changePasswordBtn) {
      changePasswordBtn.addEventListener('click', () => this.openModal('passwordModal'));
    }

    const viewOtherSessionsBtn = document.querySelector('[data-action="view-sessions"]');
    if (viewOtherSessionsBtn) {
      viewOtherSessionsBtn.addEventListener('click', () => this.viewSessions());
    }

    const deleteAccountBtn = document.querySelector('[data-action="delete-account"]');
    if (deleteAccountBtn) {
      deleteAccountBtn.addEventListener('click', () => this.confirmDeleteAccount());
    }
  }

  switchSection(section) {
    // Hide all sections
    const sections = document.querySelectorAll('.profile-section');
    sections.forEach(s => s.classList.remove('active'));

    // Remove active from all nav links
    const navLinks = document.querySelectorAll('[data-section]');
    navLinks.forEach(link => link.classList.remove('active'));

    // Show selected section
    const selectedSection = document.querySelector(`[data-section="${section}"]`);
    if (!selectedSection) {
      console.error(`Section not found: ${section}`);
      return;
    }

    const targetSection = document.querySelector(`#${section}`);
    if (targetSection) {
      targetSection.classList.add('active');
    }

    // Mark nav link as active
    selectedSection.classList.add('active');

    // Update current section
    this.currentSection = section;

    // Update page title
    const titles = {
      'profile': 'My Profile',
      'settings': 'Settings',
      'security': 'Security',
      'dashboard': 'Dashboard'
    };
    document.querySelector('.profile-header h1').textContent = titles[section] || 'Profile';
  }

  async loadProfileData() {
    try {
      // User data would be passed via Jinja2 template
      // This loads additional data like stats and activity
      await this.loadStats();
      await this.loadActivity();
    } catch (error) {
      console.error('Error loading profile data:', error);
      this.showToast('Error loading profile data', 'error');
    }
  }

  async loadStats() {
    try {
      const response = await fetch('/api/profile/stats', {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (response.ok) {
        const data = await response.json();
        this.updateStats(data);
      } else if (response.status !== 404) {
        console.warn('Stats endpoint not available');
      }
    } catch (error) {
      console.warn('Stats API not yet implemented:', error);
    }
  }

  updateStats(data) {
    const statBoxes = document.querySelectorAll('.stat-number');
    if (statBoxes.length >= 3) {
      statBoxes[0].textContent = data.total_chats || 0;
      statBoxes[1].textContent = data.videos_processed || 0;
      statBoxes[2].textContent = data.streak_days || 0;
    }
  }

  async loadActivity() {
    try {
      const response = await fetch('/api/profile/activity', {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (response.ok) {
        const data = await response.json();
        this.renderActivity(data);
      } else if (response.status !== 404) {
        console.warn('Activity endpoint not available');
      }
    } catch (error) {
      console.warn('Activity API not yet implemented:', error);
    }
  }

  renderActivity(activities) {
    const activityList = document.querySelector('.activity-list');
    if (!activityList) return;

    if (!activities || activities.length === 0) {
      activityList.innerHTML = '<div class="activity-empty">No recent activity</div>';
      return;
    }

    activityList.innerHTML = activities.map(activity => `
      <div class="activity-item">
        <div class="activity-title">${this.escapeHtml(activity.title)}</div>
        <div class="activity-time">${this.formatTime(activity.timestamp)}</div>
      </div>
    `).join('');
  }

  openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) {
      modal.classList.add('active');
      // Prevent body scroll
      document.body.style.overflow = 'hidden';
    }
  }

  closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) {
      modal.classList.remove('active');
      // Restore body scroll
      document.body.style.overflow = '';

      // Reset form if exists
      const form = modal.querySelector('form');
      if (form) {
        form.reset();
      }
    }
  }

  async handleEditProfile(e) {
    e.preventDefault();
    const form = e.target;
    const formData = new FormData(form);

    try {
      const response = await fetch('/api/profile/update', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          name: formData.get('name'),
          email: formData.get('email'),
          bio: formData.get('bio')
        })
      });

      if (response.ok) {
        this.showToast('Profile updated successfully', 'success');
        this.closeModal('editModal');
        // Reload profile data
        window.location.reload();
      } else {
        const error = await response.json();
        this.showToast(error.message || 'Error updating profile', 'error');
      }
    } catch (error) {
      console.error('Error updating profile:', error);
      this.showToast('Error updating profile', 'error');
    }
  }

  async handleChangePassword(e) {
    e.preventDefault();
    const form = e.target;
    const formData = new FormData(form);

    const newPassword = formData.get('new-password');
    const confirmPassword = formData.get('confirm-password');

    if (newPassword !== confirmPassword) {
      this.showToast('Passwords do not match', 'error');
      return;
    }

    if (newPassword.length < 8) {
      this.showToast('Password must be at least 8 characters', 'error');
      return;
    }

    try {
      const response = await fetch('/api/profile/change-password', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          current_password: formData.get('current-password'),
          new_password: newPassword
        })
      });

      if (response.ok) {
        this.showToast('Password changed successfully', 'success');
        this.closeModal('passwordModal');
      } else {
        const error = await response.json();
        this.showToast(error.message || 'Error changing password', 'error');
      }
    } catch (error) {
      console.error('Error changing password:', error);
      this.showToast('Error changing password', 'error');
    }
  }

  handleToggleChange(e) {
    const toggle = e.target;
    const settingItem = toggle.closest('.setting-item');
    const label = settingItem.querySelector('.setting-label');

    const settingName = label.textContent.toLowerCase();
    const isEnabled = toggle.checked;

    // Store preference locally
    localStorage.setItem(`profile-setting-${settingName}`, isEnabled);

    this.showToast(
      `${label.textContent} ${isEnabled ? 'enabled' : 'disabled'}`,
      'success'
    );
  }

  async viewSessions() {
    try {
      const response = await fetch('/api/profile/sessions', {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (response.ok) {
        const sessions = await response.json();
        this.displaySessions(sessions);
      }
    } catch (error) {
      console.error('Error loading sessions:', error);
    }
  }

  displaySessions(sessions) {
    const modal = document.createElement('div');
    modal.className = 'modal active';
    modal.innerHTML = `
      <div class="modal-content">
        <div class="modal-header">
          <h2>Active Sessions</h2>
          <button class="modal-close">×</button>
        </div>
        <div class="modal-form" style="max-height: 400px; overflow-y: auto;">
          ${sessions.map(session => `
            <div class="session-item">
              <div>
                <div class="session-name">${this.escapeHtml(session.device)}</div>
                <div class="session-meta">
                  ${this.escapeHtml(session.location)} • ${this.formatTime(session.last_activity)}
                </div>
              </div>
              <span class="badge ${session.is_current ? 'badge-active' : ''}">
                ${session.is_current ? 'Current' : 'Inactive'}
              </span>
            </div>
          `).join('')}
        </div>
      </div>
    `;

    document.body.appendChild(modal);

    const closeBtn = modal.querySelector('.modal-close');
    closeBtn.addEventListener('click', () => modal.remove());
    modal.addEventListener('click', (e) => {
      if (e.target === modal) modal.remove();
    });
  }

  confirmDeleteAccount() {
    const confirmed = confirm(
      'Are you sure you want to delete your account? This action cannot be undone. ' +
      'All your data will be permanently removed.'
    );

    if (confirmed) {
      const secondConfirm = prompt(
        'Type "DELETE MY ACCOUNT" to confirm permanent deletion:'
      );

      if (secondConfirm === 'DELETE MY ACCOUNT') {
        this.deleteAccount();
      } else if (secondConfirm !== null) {
        this.showToast('Deletion cancelled - incorrect confirmation text', 'error');
      }
    }
  }

  async deleteAccount() {
    try {
      const response = await fetch('/api/profile/delete', {
        method: 'DELETE',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (response.ok) {
        this.showToast('Account deleted successfully. Redirecting...', 'success');
        setTimeout(() => {
          window.location.href = '/';
        }, 2000);
      } else {
        const error = await response.json();
        this.showToast(error.message || 'Error deleting account', 'error');
      }
    } catch (error) {
      console.error('Error deleting account:', error);
      this.showToast('Error deleting account', 'error');
    }
  }

  async logout() {
    try {
      const response = await fetch('/logout', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (response.ok) {
        window.location.href = '/';
      }
    } catch (error) {
      console.error('Error logging out:', error);
      window.location.href = '/';
    }
  }

  showToast(message, type = 'success') {
    // Remove existing toasts
    const existingToasts = document.querySelectorAll('.toast.show');
    existingToasts.forEach(toast => {
      toast.classList.remove('show');
      setTimeout(() => toast.remove(), 300);
    });

    // Create toast
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    document.body.appendChild(toast);

    // Show toast
    setTimeout(() => toast.classList.add('show'), 10);

    // Auto-hide after 3 seconds
    setTimeout(() => {
      toast.classList.remove('show');
      setTimeout(() => toast.remove(), 300);
    }, 3000);
  }

  formatTime(timestamp) {
    if (!timestamp) return 'Recently';

    const date = new Date(timestamp);
    const now = new Date();
    const seconds = Math.floor((now - date) / 1000);

    if (seconds < 60) return 'Just now';
    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) return `${minutes}m ago`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours}h ago`;
    const days = Math.floor(hours / 24);
    if (days < 7) return `${days}d ago`;
    if (days < 30) return `${Math.floor(days / 7)}w ago`;

    return date.toLocaleDateString();
  }

  escapeHtml(text) {
    const map = {
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#039;'
    };
    return text.replace(/[&<>"']/g, m => map[m]);
  }
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
  new ProfileManager();
});
