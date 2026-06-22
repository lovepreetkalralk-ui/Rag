const loginForm = document.getElementById("loginForm");
const signupForm = document.getElementById("signupForm");
const tabs = document.querySelectorAll(".tab");

function setActiveTab(tabName) {
  tabs.forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.tab === tabName);
  });

  loginForm.classList.toggle("active", tabName === "login");
  signupForm.classList.toggle("active", tabName === "signup");
}

tabs.forEach((tab) => {
  tab.addEventListener("click", () => setActiveTab(tab.dataset.tab));
});

function toggleSubmitLoading(form, isLoading) {
  const submitBtn = form?.querySelector("button[type='submit']");
  if (!submitBtn) return;

  submitBtn.disabled = isLoading;
  submitBtn.classList.toggle("loading", isLoading);
}

loginForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  toggleSubmitLoading(loginForm, true);
  const formData = new FormData(loginForm);

  const payload = {
    email: formData.get("email"),
    password: formData.get("password"),
  };

  try {
    const { ok, payload: response } = await apiRequest("/login", "POST", payload);
    if (!ok) {
      showToast(response.message || "Login failed", "error");
      return;
    }

    showToast("Login successful", "success");
    setTimeout(() => {
      window.location.href = "/dashboard";
    }, 350);
  } catch (error) {
    showToast("Network error during login", "error");
  } finally {
    toggleSubmitLoading(loginForm, false);
  }
});

signupForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  toggleSubmitLoading(signupForm, true);
  const formData = new FormData(signupForm);

  const payload = {
    name: formData.get("name"),
    email: formData.get("email"),
    password: formData.get("password"),
  };

  try {
    const { ok, payload: response } = await apiRequest("/signup", "POST", payload);
    if (!ok) {
      showToast(response.message || "Signup failed", "error");
      return;
    }

    showToast("Account created. Please login.", "success");
    setActiveTab("login");
    signupForm.reset();
  } catch (error) {
    showToast("Network error during signup", "error");
  } finally {
    toggleSubmitLoading(signupForm, false);
  }
});
