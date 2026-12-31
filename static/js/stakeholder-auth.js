/* TAARAA Unified Authentication & Registration (All 5 Roles including Proof Runner) */
(function (global) {
  const S = () => global.TaaraaStore;
  const UI = () => global.TaaraaUI;
  const esc = (v) => (S() ? S().escapeHtml(v) : String(v ?? ''));

  const ROLE_OPTIONS = [
    { key: 'printer', label: 'Printer', badge: 'PRINTER', prefix: 'PRN' },
    { key: 'fabricator', label: 'Fabricator', badge: 'FABRICATOR', prefix: 'FAB' },
    { key: 'logistics', label: 'Logistic', badge: 'LOGISTICS PARTNER', prefix: 'LOG' },
    { key: 'installer', label: 'Installer', badge: 'INSTALLER', prefix: 'INS' },
    { key: 'proof-runner', label: 'Proof Runner', roleLabel: 'ProofRunner™', badge: 'PROOFRUNNER™', prefix: 'PRF' },
  ];

  function normalizeStakeholderId(raw) {
    return String(raw || '').trim().replace(/\s+/g, '').toUpperCase();
  }

  function genLocalSid(roleKey) {
    const found = ROLE_OPTIONS.find((r) => r.key === roleKey);
    const pfx = found ? found.prefix : 'STK';
    return `STK-${pfx}-${Math.floor(10000 + Math.random() * 90000)}`;
  }

  function renderAuthTabs(activePage) {
    const isSignin = activePage === 'signin';
    const tabStyle = (active) =>
      active
        ? 'flex:1;text-align:center;padding:8px 12px;border-radius:9px;font-size:13px;font-weight:700;background:#ffffff;color:#0f172a;text-decoration:none;box-shadow:0 1px 2px rgba(15,23,42,.08)'
        : 'flex:1;text-align:center;padding:8px 12px;border-radius:9px;font-size:13px;font-weight:700;color:#475569;text-decoration:none';
    return `
      <div class="auth-switch-tabs" style="display:flex;gap:6px;background:#f1f5f9;padding:4px;border-radius:12px;margin-bottom:16px">
        <a href="/signin" style="${tabStyle(isSignin)}">Sign In</a>
        <a href="/register" style="${tabStyle(!isSignin)}">Register</a>
      </div>
    `;
  }

  function initSignIn() {
    const mount = document.getElementById('stakeholder-signin-mount');
    if (!mount) return;
    let showPass = false;
    let authError = '';
    let userEmail = '';
    let userPass = '';

    try {
      const qp = new URLSearchParams(window.location.search);
      userEmail = (
        qp.get('email') ||
        localStorage.getItem('taaraa_stk_remembered_email') ||
        localStorage.getItem('taaraa_pr_remembered_email') ||
        ''
      ).trim();
    } catch {}

    const draw = () => {
      mount.innerHTML = `
        <div>
          ${renderAuthTabs('signin')}
          <h1>Sign In</h1>
          ${authError ? `<div style="background:#fef2f2;border:1px solid #fecaca;color:#b91c1c;padding:9px 12px;border-radius:8px;font-size:12.5px;margin-bottom:12px" data-si-error>${esc(authError)}</div>` : ''}
          <form data-signin-form>
            <label class="field"><span>Email</span><input type="email" required placeholder="you@company.com" value="${esc(userEmail)}" data-si-email /></label>
            <label class="field">
              <span>Password</span>
              <div class="password-box">
                <input type="${showPass ? 'text' : 'password'}" required placeholder="Password" value="${esc(userPass)}" data-si-pass />
                <button type="button" class="btn-ghost icon-button" data-toggle-pass aria-label="${showPass ? 'Hide password' : 'Show password'}">${global.icon(showPass ? 'eye-off' : 'eye', 17)}</button>
              </div>
            </label>
            <button class="btn-primary w-full mt-4" type="submit">Sign In ${global.icon('arrow-right', 15)}</button>
          </form>
        </div>
      `;
      global.refreshIcons(mount);

      const clearErr = () => {
        authError = '';
        mount.querySelector('[data-si-error]')?.remove();
      };
      mount.querySelector('[data-si-email]')?.addEventListener('input', (e) => {
        userEmail = e.target.value;
        clearErr();
      });
      mount.querySelector('[data-si-pass]')?.addEventListener('input', (e) => {
        userPass = e.target.value;
        clearErr();
      });
      mount.querySelector('[data-toggle-pass]')?.addEventListener('click', () => {
        showPass = !showPass;
        draw();
      });

      mount.querySelector('[data-signin-form]')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const em = (mount.querySelector('[data-si-email]')?.value || userEmail).trim().toLowerCase();
        const pw = mount.querySelector('[data-si-pass]')?.value ?? userPass;
        userEmail = em;
        userPass = pw;
        const submitBtn = mount.querySelector('[data-signin-form] button[type="submit"]');
        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.textContent = 'Signing in...';
        }
        let match = null;
        let serverProfile = null;
        let serverError = '';
        try {
          const res = await fetch('/api/auth/signin', {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email: em, password: pw }),
          });
          const data = await res.json().catch(() => ({}));
          if (res.ok && data?.success && data.user) {
            match = data.user;
            serverProfile = data.profile || null;
          } else if (data?.error) {
            serverError = data.error;
          }
        } catch {
          serverError = 'Unable to connect to authentication server. Please try again.';
        }
        if (!match) {
          authError = serverError || 'Invalid email or password. Please check your credentials and try again.';
          draw();
          return;
        }
        const finalRole = match.role || 'printer';
        const roleMeta = ROLE_OPTIONS.find((r) => r.key === finalRole) || ROLE_OPTIONS[0];
        const finalTarget = match.target || `/portal/${finalRole}`;
        try {
          localStorage.setItem('taaraa_stk_remembered_email', match.email || em);
          if (finalRole === 'proof-runner') {
            localStorage.setItem('taaraa_pr_remembered_email', match.email || em);
          }
          if (serverProfile && typeof serverProfile === 'object') {
            localStorage.setItem(`taaraa-stakeholder-${finalRole}`, JSON.stringify(serverProfile));
          }
          localStorage.setItem(
            'taaraa_stakeholder_session',
            JSON.stringify({
              signedIn: true,
              email: match.email,
              stakeholderId: match.stakeholderId || match.nizamId || '',
              role: finalRole,
              label: match.label || roleMeta.label,
              target: finalTarget,
              signedInAt: new Date().toISOString(),
            })
          );
        } catch {}
        window.location.href = finalTarget;
      });
    };

    draw();
  }

  function initRegister() {
    const mount = document.getElementById('stakeholder-register-mount');
    if (!mount) return;

    let selectedRole = ROLE_OPTIONS[0].key;
    try {
      const qp = new URLSearchParams(window.location.search);
      const rParam = String(qp.get('role') || '').trim().toLowerCase();
      if (ROLE_OPTIONS.some((r) => r.key === rParam)) selectedRole = rParam;
    } catch {}

    let loadedAgencies = [];
    let formValues = {
      agencyId: '',
      businessName: '',
      mobile: '',
      email: '',
      address: '',
      coverageArea: '',
      pincode: '',
      password: '',
      vehicleType: '',
      vehicleName: '',
      vehicleNumber: '',
      dlNumber: '',
    };
    let dlFileDataUrl = '';
    let dlFileName = '';
    let dlFileSizeLabel = '';
    let dlIsPdf = false;

    const loadAgenciesList = async () => {
      try {
        const res = await fetch('/api/db/agencies');
        if (res.ok) {
          const data = await res.json();
          loadedAgencies = Array.isArray(data?.agencies) ? data.agencies : [];
        }
      } catch {}
      applyAgenciesToSelect();
    };

    const applyAgenciesToSelect = () => {
      const agencySelect = mount.querySelector('[data-reg-agency]');
      if (!agencySelect) return;
      if (loadedAgencies.length) {
        const curVal = formValues.agencyId || (loadedAgencies[0].agencyId || loadedAgencies[0].code || '');
        formValues.agencyId = curVal;
        agencySelect.innerHTML = loadedAgencies
          .map((a) => {
            const aid = a.agencyId || a.code || '';
            return `<option value="${esc(aid)}" ${aid === curVal ? 'selected' : ''}>${esc(a.name || 'Agency')} — ${esc(aid)}${a.agencyStakeholderId ? ` (${esc(a.agencyStakeholderId)})` : ''}</option>`;
          })
          .join('');
      } else {
        agencySelect.innerHTML = `<option value="">Auto-link to active Agency</option>`;
      }
    };

    const refreshAutoStakeholderId = async (roleKey) => {
      const sidInput = mount.querySelector('[data-reg-sid]');
      if (sidInput) sidInput.value = genLocalSid(roleKey);
      try {
        const res = await fetch(`/api/auth/next-stakeholder-id?role=${encodeURIComponent(roleKey)}`);
        if (res.ok) {
          const data = await res.json();
          if (data?.stakeholderId && sidInput && mount.contains(sidInput)) {
            sidInput.value = data.stakeholderId;
          }
        }
      } catch {}
    };

    const captureCurrentFormValues = () => {
      const form = mount.querySelector('[data-sh-reg-form]');
      if (!form) return;
      form.querySelectorAll('input[name], select[name]').forEach((el) => {
        if (el.type === 'file' || el.name === 'stakeholderId' || el.name === 'role') return;
        formValues[el.name] = el.value;
      });
    };

    const updateDlPreviewUI = () => {
      const dlDropzone = mount.querySelector('[data-pr-dl-dropzone]');
      const dlPreview = mount.querySelector('[data-pr-dl-preview]');
      const dlImg = mount.querySelector('[data-pr-dl-img]');
      const dlPdfIcon = mount.querySelector('[data-pr-dl-pdf-icon]');
      const dlNameEl = mount.querySelector('[data-pr-dl-name]');
      const dlSizeEl = mount.querySelector('[data-pr-dl-size]');
      const dlLabel = mount.querySelector('[data-pr-dl-label]');
      if (!dlDropzone || !dlPreview) return;
      if (dlFileDataUrl) {
        dlPreview.style.display = 'flex';
        if (dlImg) {
          if (dlIsPdf) {
            dlImg.style.display = 'none';
            dlImg.src = '';
          } else {
            dlImg.src = dlFileDataUrl;
            dlImg.style.display = 'block';
          }
        }
        if (dlPdfIcon) dlPdfIcon.style.display = dlIsPdf ? 'inline-flex' : 'none';
        if (dlNameEl) dlNameEl.textContent = dlFileName;
        if (dlSizeEl) dlSizeEl.textContent = dlFileSizeLabel;
        if (dlLabel) dlLabel.textContent = 'Click to replace Driving Licence image';
        dlDropzone.style.borderColor = '#059669';
      } else {
        dlPreview.style.display = 'none';
        if (dlImg) {
          dlImg.src = '';
          dlImg.style.display = 'none';
        }
        if (dlPdfIcon) dlPdfIcon.style.display = 'none';
        if (dlLabel) dlLabel.textContent = 'Click to upload Driving Licence image';
        dlDropzone.style.borderColor = '#94a3b8';
      }
    };

    const draw = () => {
      const isPR = selectedRole === 'proof-runner';
      const initialSid = genLocalSid(selectedRole);

      mount.innerHTML = `
        <div>
          ${renderAuthTabs('register')}
          <h1>Register</h1>
          <div data-reg-error style="display:none;background:#fef2f2;border:1px solid #fecaca;color:#b91c1c;padding:9px 12px;border-radius:8px;font-size:12.5px;margin-bottom:12px"></div>
          <form data-sh-reg-form>
            <div class="form-grid">
              <label class="field">
                <span>Role<b> *</b></span>
                <select name="role" required data-reg-role>
                  ${ROLE_OPTIONS.map((r) => `<option value="${esc(r.key)}" ${r.key === selectedRole ? 'selected' : ''}>${esc(r.label)}</option>`).join('')}
                </select>
              </label>
              <label class="field">
                <span>Stakeholder ID<b> *</b></span>
                <input name="stakeholderId" type="text" required readonly value="${esc(initialSid)}" autocomplete="off" data-reg-sid style="background:#f8fafc;font-weight:700;color:#044B8A;cursor:default" />
              </label>
              <label class="field" style="grid-column:1/-1">
                <span>Agency</span>
                <select name="agencyId" data-reg-agency>
                  <option value="">Select Agency</option>
                </select>
              </label>
              <label class="field"><span>${isPR ? 'Full Name' : 'Business Name'}<b> *</b></span><input name="businessName" type="text" required value="${esc(formValues.businessName)}" placeholder="${isPR ? 'Your Name' : 'Business Name'}" /></label>
              <label class="field"><span>Mobile<b> *</b></span><input name="mobile" type="tel" required value="${esc(formValues.mobile)}" placeholder="Mobile" /></label>
              <label class="field"><span>Email<b> *</b></span><input name="email" type="email" required value="${esc(formValues.email)}" placeholder="Email" /></label>
              <label class="field"><span>Address<b> *</b></span><input name="address" type="text" required value="${esc(formValues.address)}" placeholder="Address" /></label>
              ${
                isPR
                  ? `<label class="field"><span>Coverage Area<b> *</b></span><input name="coverageArea" type="text" required value="${esc(formValues.coverageArea)}" placeholder="e.g. Chennai Central • 5 km Radius" /></label>`
                  : ''
              }
              <label class="field"><span>Pincode<b> *</b></span><input name="pincode" type="text" required value="${esc(formValues.pincode)}" placeholder="Pincode" /></label>
              <label class="field"><span>Password<b> *</b></span><input name="password" type="password" minlength="4" required value="${esc(formValues.password)}" placeholder="Password" /></label>
              ${
                isPR
                  ? `
                  <div style="grid-column:1/-1;border-top:1px solid #e2e8f0;padding-top:14px;margin-top:4px;display:flex;align-items:center;gap:8px;color:#044B8A;font-size:12.5px;font-weight:800;letter-spacing:.02em;text-transform:uppercase">
                    ${global.icon('bike', 15)} Vehicle &amp; Driving Licence Details
                  </div>
                  <label class="field">
                    <span>Vehicle Type<b> *</b></span>
                    <select name="vehicleType" required>
                      <option value="">Select Vehicle Type</option>
                      ${[
                        'Two Wheeler (Bike / Scooter)',
                        'Three Wheeler (Auto)',
                        'Four Wheeler (Car / Van)',
                        'Electric Vehicle (EV)',
                        'Bicycle',
                        'Other',
                      ]
                        .map((vt) => `<option value="${esc(vt)}" ${formValues.vehicleType === vt ? 'selected' : ''}>${esc(vt)}</option>`)
                        .join('')}
                    </select>
                  </label>
                  <label class="field">
                    <span>Vehicle Name / Model<b> *</b></span>
                    <input name="vehicleName" type="text" required value="${esc(formValues.vehicleName)}" placeholder="e.g. Honda Activa 6G" />
                  </label>
                  <label class="field">
                    <span>Vehicle Number</span>
                    <input name="vehicleNumber" type="text" value="${esc(formValues.vehicleNumber)}" placeholder="e.g. TN 01 AB 1234" style="text-transform:uppercase" />
                  </label>
                  <label class="field">
                    <span>Driving Licence (DL) Number<b> *</b></span>
                    <input name="dlNumber" type="text" required value="${esc(formValues.dlNumber)}" placeholder="e.g. TN0120220001234" style="text-transform:uppercase" />
                  </label>
                  <div class="field" style="grid-column:1/-1">
                    <span>Driving Licence Image<b> *</b></span>
                    <label data-pr-dl-dropzone style="display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;padding:16px;border:1.5px dashed #94a3b8;border-radius:12px;background:#f8fafc;cursor:pointer;text-align:center;transition:border-color .15s ease,background .15s ease">
                      <span style="color:#044B8A;display:inline-flex">${global.icon('upload-cloud', 22)}</span>
                      <strong style="font-size:12.5px;color:#0f172a" data-pr-dl-label>Click to upload Driving Licence image</strong>
                      <small style="font-size:11px;color:#64748b">PNG, JPG, WEBP or PDF • Max 5 MB</small>
                      <input type="file" name="dlImage" accept="image/*,.pdf" data-pr-dl-file style="position:absolute;width:1px;height:1px;opacity:0;pointer-events:none" />
                    </label>
                    <div data-pr-dl-preview style="display:none;margin-top:8px;padding:10px;border:1px solid #cbd5e1;border-radius:10px;background:#ffffff;align-items:center;justify-content:space-between;gap:12px">
                      <div style="display:flex;align-items:center;gap:10px;min-width:0">
                        <img data-pr-dl-img src="" alt="Driving Licence Preview" style="width:68px;height:44px;object-fit:cover;border-radius:6px;border:1px solid #e2e8f0;flex-shrink:0;display:none" />
                        <span data-pr-dl-pdf-icon style="width:44px;height:44px;border-radius:8px;background:#eff6ff;color:#044B8A;display:none;align-items:center;justify-content:center;flex-shrink:0">${global.icon('file-text', 20)}</span>
                        <div style="min-width:0">
                          <strong data-pr-dl-name style="display:block;font-size:12px;color:#0f172a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:260px"></strong>
                          <small data-pr-dl-size style="font-size:11px;color:#059669;font-weight:600"></small>
                        </div>
                      </div>
                      <button type="button" data-pr-dl-remove class="btn-outline" style="padding:5px 10px;font-size:11.5px;color:#b91c1c;border-color:#fecaca;flex-shrink:0">Remove</button>
                    </div>
                  </div>
                  `
                  : ''
              }
            </div>
            <button type="submit" class="btn-primary w-full mt-4">Register ${global.icon('arrow-right', 15)}</button>
          </form>
        </div>
      `;
      global.refreshIcons(mount);
      applyAgenciesToSelect();
      refreshAutoStakeholderId(selectedRole);
      updateDlPreviewUI();

      const errBox = mount.querySelector('[data-reg-error]');
      const showRegError = (msg) => {
        if (!errBox) return;
        errBox.style.display = msg ? 'block' : 'none';
        errBox.textContent = msg || '';
      };

      // Switch role dynamically (preserving typed fields; shows Proof Runner section inline)
      mount.querySelector('[data-reg-role]')?.addEventListener('change', (e) => {
        captureCurrentFormValues();
        selectedRole = e.target.value || ROLE_OPTIONS[0].key;
        draw();
      });

      // Driving Licence file upload preview (Proof Runner role only)
      const compressDlImage = (dataUrl) =>
        new Promise((resolve) => {
          if (typeof dataUrl !== 'string' || !dataUrl.toLowerCase().startsWith('data:image/') || dataUrl.length <= 2400000) {
            return resolve(dataUrl);
          }
          try {
            const img = new Image();
            img.onload = () => {
              try {
                const ow = img.naturalWidth || img.width || 1280;
                const oh = img.naturalHeight || img.height || 720;
                const canvas = document.createElement('canvas');
                const ctx = canvas.getContext('2d');
                if (!ctx) return resolve(dataUrl);
                let out = dataUrl;
                for (const [maxDim, q] of [[1800, 0.84], [1440, 0.76], [1200, 0.68], [960, 0.58]]) {
                  const s = Math.min(1, maxDim / Math.max(ow, oh));
                  canvas.width = Math.max(1, Math.round(ow * s));
                  canvas.height = Math.max(1, Math.round(oh * s));
                  ctx.fillStyle = '#ffffff';
                  ctx.fillRect(0, 0, canvas.width, canvas.height);
                  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
                  out = canvas.toDataURL('image/jpeg', q);
                  if (out.length <= 2400000) break;
                }
                resolve(out);
              } catch {
                resolve(dataUrl);
              }
            };
            img.onerror = () => resolve(dataUrl);
            img.src = dataUrl;
          } catch {
            resolve(dataUrl);
          }
        });

      const dlInput = mount.querySelector('[data-pr-dl-file]');
      dlInput?.addEventListener('change', (ev) => {
        showRegError('');
        const file = ev.target.files?.[0];
        if (!file) {
          dlFileDataUrl = '';
          dlFileName = '';
          dlFileSizeLabel = '';
          dlIsPdf = false;
          updateDlPreviewUI();
          return;
        }
        const maxPdfBytes = 3 * 1024 * 1024;
        const maxImgBytes = 15 * 1024 * 1024;
        const isPdfFile = (file.type || '') === 'application/pdf' || (file.name || '').toLowerCase().endsWith('.pdf');
        if (file.size > (isPdfFile ? maxPdfBytes : maxImgBytes)) {
          dlInput.value = '';
          dlFileDataUrl = '';
          dlFileName = '';
          dlFileSizeLabel = '';
          dlIsPdf = false;
          updateDlPreviewUI();
          showRegError(isPdfFile ? 'PDF Driving Licence must be 3 MB or smaller.' : 'Driving Licence image must be 15 MB or smaller.');
          return;
        }
        const reader = new FileReader();
        reader.onload = async () => {
          const rawUrl = String(reader.result || '');
          const compressed = isPdfFile ? rawUrl : await compressDlImage(rawUrl);
          dlFileDataUrl = compressed;
          dlFileName = file.name || 'driving_licence';
          dlIsPdf = isPdfFile;
          const approxKb = Math.round((compressed.length * 0.75) / 1024);
          dlFileSizeLabel = `Ready • ${approxKb} KB`;
          updateDlPreviewUI();
        };
        reader.readAsDataURL(file);
      });

      mount.querySelector('[data-pr-dl-remove]')?.addEventListener('click', (ev) => {
        ev.preventDefault();
        if (dlInput) dlInput.value = '';
        dlFileDataUrl = '';
        dlFileName = '';
        dlFileSizeLabel = '';
        dlIsPdf = false;
        updateDlPreviewUI();
      });

      mount.querySelector('[data-sh-reg-form]')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        showRegError('');
        captureCurrentFormValues();
        const v = Object.fromEntries(new FormData(e.target).entries());
        const roleMeta = ROLE_OPTIONS.find((r) => r.key === v.role) || ROLE_OPTIONS[0];
        const isProofRunner = roleMeta.key === 'proof-runner';
        let stakeholderId = normalizeStakeholderId(v.stakeholderId) || genLocalSid(roleMeta.key);
        const selectedAgencyId = normalizeStakeholderId(v.agencyId || '');
        const selectedAgencyObj = loadedAgencies.find((a) => normalizeStakeholderId(a.agencyId || a.code) === selectedAgencyId) || null;
        const emailClean = String(v.email || '').trim().toLowerCase();
        const submitBtn = mount.querySelector('[data-sh-reg-form] button[type="submit"]');

        const vehicleType = String(v.vehicleType || '').trim();
        const vehicleName = String(v.vehicleName || '').trim();
        const vehicleNumber = String(v.vehicleNumber || '').trim().toUpperCase();
        const dlNumber = String(v.dlNumber || '').trim().toUpperCase();

        if (isProofRunner) {
          if (!vehicleType) {
            showRegError('Please select your vehicle type.');
            return;
          }
          if (!vehicleName) {
            showRegError('Please enter your vehicle name / model.');
            return;
          }
          if (!dlNumber) {
            showRegError('Please enter your Driving Licence (DL) number.');
            return;
          }
          if (!dlFileDataUrl) {
            showRegError('Please upload your Driving Licence image.');
            return;
          }
        }

        const restoreBtn = () => {
          if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = `Register ${global.icon('arrow-right', 15)}`;
            global.refreshIcons(submitBtn);
          }
        };

        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.textContent = isProofRunner ? 'Uploading Licence...' : 'Creating Account...';
        }

        let dlImageUrl = '';
        let dlImageObjectKey = '';
        let dlImageIsSupabase = false;
        if (isProofRunner && dlFileDataUrl) {
          try {
            const upRes = await fetch('/api/supabase/upload', {
              method: 'POST',
              credentials: 'same-origin',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                fileDataOrUrl: dlFileDataUrl,
                folder: `taaraa_os/stakeholders/driving_licences/${stakeholderId}`,
                fileName: `${stakeholderId}_${dlNumber.replace(/[^A-Z0-9_-]/g, '') || 'dl'}_${dlFileName || 'licence'}`,
              }),
            });
            const upData = await upRes.json().catch(() => ({}));
            if (upRes.ok && upData?.success && upData.url) {
              dlImageUrl = upData.url;
              dlImageObjectKey = upData.objectKey || '';
              dlImageIsSupabase = Boolean(upData.isSupabase);
            } else {
              showRegError(upData?.error || 'Could not upload Driving Licence image. Please try again.');
              restoreBtn();
              return;
            }
          } catch {
            showRegError('Could not upload Driving Licence image. Please check your connection and try again.');
            restoreBtn();
            return;
          }
          if (submitBtn) submitBtn.textContent = 'Creating Account...';
        }

        const profileObj = {
          businessName: String(v.businessName || '').trim(),
          role: roleMeta.key,
          roleLabel: roleMeta.roleLabel || roleMeta.label,
          roleBadge: roleMeta.badge,
          stakeholderId,
          agencyId: selectedAgencyId,
          agencyCode: selectedAgencyId,
          agencyName: selectedAgencyObj?.name || '',
          agencyStakeholderId: selectedAgencyObj?.agencyStakeholderId || '',
          gst: '',
          mobile: String(v.mobile || '').trim(),
          email: emailClean,
          address: String(v.address || '').trim(),
          ...(isProofRunner
            ? {
                coverageArea: String(v.coverageArea || '').trim() || 'Chennai Central • 5 km Radius',
                vehicleType,
                vehicleName,
                vehicleNumber,
                dlNumber,
                dlImageUrl,
                dlImageName: dlFileName,
                dlImageObjectKey,
                dlImageIsSupabase,
              }
            : {}),
          pincode: String(v.pincode || '').trim(),
          nizamId: stakeholderId,
          avatar: '/assets/ravi_avatar.jpg',
          walletBalance: isProofRunner ? 12093.2 : 45200,
        };

        try {
          const regRes = await fetch('/api/auth/register', {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              email: emailClean,
              password: v.password || '',
              role: roleMeta.key,
              label: roleMeta.label,
              stakeholderId,
              agencyId: selectedAgencyId,
              agencyName: selectedAgencyObj?.name || '',
              ...(isProofRunner
                ? {
                    vehicleType,
                    vehicleName,
                    vehicleNumber,
                    dlNumber,
                    dlImageUrl,
                    dlImageName: dlFileName,
                    dlImageObjectKey,
                    dlImageIsSupabase,
                  }
                : {}),
              profile: profileObj,
            }),
          });
          const regData = await regRes.json().catch(() => ({}));
          if (!regRes.ok || !regData?.success) {
            showRegError(regData?.error || 'Could not complete registration. Please try again.');
            restoreBtn();
            return;
          }
          stakeholderId = regData.stakeholderId || regData.user?.stakeholderId || stakeholderId;
          profileObj.stakeholderId = stakeholderId;
          profileObj.nizamId = stakeholderId;
          if (regData.agencyId) {
            profileObj.agencyId = regData.agencyId;
            profileObj.agencyCode = regData.agencyId;
          }
        } catch {
          showRegError('Unable to complete signup right now. Please try again.');
          restoreBtn();
          return;
        }

        try {
          localStorage.setItem('taaraa_stk_remembered_email', emailClean);
          if (isProofRunner) localStorage.setItem('taaraa_pr_remembered_email', emailClean);
          localStorage.setItem(`taaraa-stakeholder-${roleMeta.key}`, JSON.stringify(profileObj));
          localStorage.removeItem('taaraa_stakeholder_users');
          localStorage.removeItem('taaraa_proof_runner_users');
        } catch {}

        if (S() && S().syncStakeholderToDb) {
          S().syncStakeholderToDb(roleMeta.key, { profile: profileObj });
        }

        const signinUrl = `/signin?email=${encodeURIComponent(emailClean)}&registered=1`;
        mount.innerHTML = `
          <div style="text-align:center;padding:8px 4px">
            <div style="width:54px;height:54px;border-radius:999px;background:#ecfdf5;border:1px solid #6ee7b7;color:#059669;display:inline-flex;align-items:center;justify-content:center;margin-bottom:12px">${global.icon('check-circle-2', 28)}</div>
            <h1 style="margin:0 0 6px">Registered</h1>
            <p style="font-size:12.5px;color:#64748b;margin:0 0 14px">Role: <strong>${esc(roleMeta.label)}</strong></p>
            <div style="background:#f8fafc;border:1.5px solid #e2e8f0;border-radius:14px;padding:16px;text-align:left;margin-bottom:18px">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap">
                <div>
                  <span style="display:block;font-size:10.5px;font-weight:700;text-transform:uppercase;color:#64748b">Stakeholder ID</span>
                  <strong style="font-size:18px;color:#044B8A;letter-spacing:0.04em">${esc(stakeholderId)}</strong>
                </div>
                <button type="button" class="btn-outline" style="padding:6px 12px;font-size:12px" data-copy-reg-stk>${global.icon('copy', 13)} Copy</button>
              </div>
              ${
                isProofRunner
                  ? `<div style="border-top:1px solid #e2e8f0;margin-top:12px;padding-top:10px;font-size:12px;color:#475569;display:grid;gap:4px">
                      <div><strong>Vehicle:</strong> ${esc(vehicleName)} (${esc(vehicleType)})${vehicleNumber ? ` · ${esc(vehicleNumber)}` : ''}</div>
                      <div><strong>DL Number:</strong> ${esc(dlNumber)} • <span style="color:#059669;font-weight:700">Uploaded ✓</span></div>
                    </div>`
                  : ''
              }
            </div>
            <a href="${signinUrl}" class="btn-primary w-full" style="display:inline-flex;align-items:center;justify-content:center;gap:8px;text-decoration:none">Sign In ${global.icon('arrow-right', 15)}</a>
          </div>
        `;
        global.refreshIcons(mount);
        mount.querySelector('[data-copy-reg-stk]')?.addEventListener('click', (ev) => {
          navigator.clipboard?.writeText(stakeholderId);
          ev.currentTarget.textContent = 'Copied!';
        });
      });
    };

    draw();
    loadAgenciesList();
  }

  document.addEventListener('DOMContentLoaded', () => {
    const switcher = document.querySelector('[data-mount-all-screens]');
    if (switcher && UI() && UI().mountAllScreensMenu) {
      UI().mountAllScreensMenu(switcher);
    }
    initSignIn();
    initRegister();
  });
})(window);
