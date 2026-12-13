import React, { useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { 
  faUser, 
  faEnvelope, 
  faLock, 
  faBuilding,
  faStethoscope,
  faHeartbeat,
  faBrain,
  faBaby,
  faBone,
  faHospitalUser,
  faEye,
  faEyeSlash
} from '@fortawesome/free-solid-svg-icons';
import './RegisterPage.css';

const RegisterPage = () => {
  const { role } = useParams();
  const navigate = useNavigate();
  const [formData, setFormData] = useState({
    fullName: '',
    email: '',
    password: '',
    confirmPassword: '',
    institution: '',
    speciality: '',
    agreeTerms: false
  });
  const [errors, setErrors] = useState({});
  const [isLoading, setIsLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const roleTitle = role === 'doctor' ? 'Doctor' : 'Medical Delegate';
  const roleIcon = role === 'doctor' ? faStethoscope : faBuilding;

  // Specialities list for doctors
  const specialities = [
    { value: '', label: 'Select your speciality', icon: faHospitalUser },
    { value: 'general', label: 'General Medicine', icon: faHospitalUser },
    { value: 'cardiology', label: 'Cardiology', icon: faHeartbeat },
    { value: 'neurology', label: 'Neurology', icon: faBrain },
    { value: 'pediatrics', label: 'Pediatrics', icon: faBaby },
    { value: 'orthopedics', label: 'Orthopedics', icon: faBone },
  ];

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target;
    setFormData({
      ...formData,
      [name]: type === 'checkbox' ? checked : value
    });
    if (errors[name]) {
      setErrors({ ...errors, [name]: '' });
    }
  };

  const validateForm = () => {
    const newErrors = {};
    if (!formData.fullName.trim()) newErrors.fullName = 'Full name required';
    if (!formData.email) newErrors.email = 'Email required';
    if (!formData.email.includes('@')) newErrors.email = 'Invalid email';
    if (!formData.password) newErrors.password = 'Password required';
    if (formData.password.length < 6) newErrors.password = 'Minimum 6 characters';
    if (formData.password !== formData.confirmPassword) {
      newErrors.confirmPassword = 'Passwords do not match';
    }
    if (role === 'doctor' && !formData.speciality) {
      newErrors.speciality = 'Please select your speciality';
    }
    if (!formData.agreeTerms) newErrors.agreeTerms = 'You must accept terms';
    return newErrors;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const newErrors = validateForm();
    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setIsLoading(true);
    
    setTimeout(() => {
      setIsLoading(false);
      navigate(`/login/${role}`);
    }, 1500);
  };

  // Get icon for selected speciality
  const getSpecialityIcon = () => {
    const speciality = specialities.find(s => s.value === formData.speciality);
    return speciality ? speciality.icon : faHospitalUser;
  };

  return (
    <div className="register-page">
      <div className="register-container">
        <div className="register-card fade-in-up">
          <div className="register-header">
            <div className="register-role-icon">
              <FontAwesomeIcon icon={roleIcon} />
            </div>
            <h2>Create {roleTitle} Account</h2>
            <p>Join ALIA and start your medical training</p>
          </div>

          <form onSubmit={handleSubmit} className="register-form">
            <div className="form-row">
              <div className="form-group">
                <label>
                  <FontAwesomeIcon icon={faUser} className="label-icon" />
                  Full name
                </label>
                <input
                  type="text"
                  name="fullName"
                  value={formData.fullName}
                  onChange={handleChange}
                  placeholder={role === 'doctor' ? "Dr. Jean Dupont" : "Jean Dupont"}
                  className={errors.fullName ? 'error' : ''}
                />
                {errors.fullName && <span className="error-text">{errors.fullName}</span>}
              </div>

              <div className="form-group">
                <label>
                  <FontAwesomeIcon icon={faEnvelope} className="label-icon" />
                  Email address
                </label>
                <input
                  type="email"
                  name="email"
                  value={formData.email}
                  onChange={handleChange}
                  placeholder="name@laboratory.com"
                  className={errors.email ? 'error' : ''}
                />
                {errors.email && <span className="error-text">{errors.email}</span>}
              </div>
            </div>

            <div className="form-row">
              <div className="form-group">
                <label>
                  <FontAwesomeIcon icon={faBuilding} className="label-icon" />
                  {role === 'doctor' ? 'Hospital / Clinic' : 'Laboratory / Company'}
                </label>
                <input
                  type="text"
                  name="institution"
                  value={formData.institution}
                  onChange={handleChange}
                  placeholder={role === 'doctor' ? "Hospital name" : "Laboratory name"}
                />
              </div>

              {/* Speciality - Only for doctors */}
              {role === 'doctor' && (
                <div className="form-group">
                  <label>
                    <FontAwesomeIcon icon={faStethoscope} className="label-icon" />
                    Medical Speciality
                  </label>
                  <div className="select-wrapper">
                    <select
                      name="speciality"
                      value={formData.speciality}
                      onChange={handleChange}
                      className={errors.speciality ? 'error' : ''}
                    >
                      {specialities.map(spec => (
                        <option key={spec.value} value={spec.value}>
                          {spec.label}
                        </option>
                      ))}
                    </select>
                    <FontAwesomeIcon icon={getSpecialityIcon()} className="select-icon" />
                  </div>
                  {errors.speciality && <span className="error-text">{errors.speciality}</span>}
                </div>
              )}
            </div>

            <div className="form-row">
              <div className="form-group">
                <label>
                  <FontAwesomeIcon icon={faLock} className="label-icon" />
                  Password
                </label>
                <div className="password-wrapper">
                  <input
                    type={showPassword ? "text" : "password"}
                    name="password"
                    value={formData.password}
                    onChange={handleChange}
                    placeholder="••••••••"
                    className={errors.password ? 'error' : ''}
                  />
                  <button 
                    type="button" 
                    className="password-toggle"
                    onClick={() => setShowPassword(!showPassword)}
                  >
                    <FontAwesomeIcon icon={showPassword ? faEyeSlash : faEye} />
                  </button>
                </div>
                {errors.password && <span className="error-text">{errors.password}</span>}
              </div>

              <div className="form-group">
                <label>
                  <FontAwesomeIcon icon={faLock} className="label-icon" />
                  Confirm password
                </label>
                <div className="password-wrapper">
                  <input
                    type={showConfirmPassword ? "text" : "password"}
                    name="confirmPassword"
                    value={formData.confirmPassword}
                    onChange={handleChange}
                    placeholder="••••••••"
                    className={errors.confirmPassword ? 'error' : ''}
                  />
                  <button 
                    type="button" 
                    className="password-toggle"
                    onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  >
                    <FontAwesomeIcon icon={showConfirmPassword ? faEyeSlash : faEye} />
                  </button>
                </div>
                {errors.confirmPassword && <span className="error-text">{errors.confirmPassword}</span>}
              </div>
            </div>

            <div className="terms-group">
              <label className="checkbox">
                <input
                  type="checkbox"
                  name="agreeTerms"
                  checked={formData.agreeTerms}
                  onChange={handleChange}
                />
                <span>I agree to the <a href="#">Terms of Service</a> and <a href="#">Privacy Policy</a></span>
              </label>
              {errors.agreeTerms && <span className="error-text">{errors.agreeTerms}</span>}
            </div>

            <button type="submit" className="btn-register" disabled={isLoading}>
              {isLoading ? (
                <span className="loading-spinner"></span>
              ) : (
                <>Create {roleTitle} Account <span className="arrow">→</span></>
              )}
            </button>
          </form>

          <div className="register-footer">
            <p>
              Already have an account?{' '}
              <Link to={`/login/${role}`} className="login-link">
                Sign in
              </Link>
            </p>
            <Link to="/" className="back-link">
              ← Back to home
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};

export default RegisterPage;