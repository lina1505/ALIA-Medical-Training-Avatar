import axios from "axios";

const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export const getOverview = () => axios.get(`${API}/dashboard/overview`);

export const getUsers = () => axios.get(`${API}/dashboard/users`);

export const getModes = () => axios.get(`${API}/dashboard/modes`);

export const getSessions = (userId) =>
  axios.get(`${API}/dashboard/sessions${userId ? `?user_id=${userId}` : ""}`);

export const getProgress = (userId) =>
  axios.get(`${API}/dashboard/progress/${userId}`);

export const getDifficulty = () => axios.get(`${API}/dashboard/difficulty`);

export const getProducts = () => axios.get(`${API}/dashboard/products`);

export const getDialogues = (sessionId) =>
  axios.get(`${API}/dashboard/dialogues/${sessionId}`);

export const getScore = (sessionId) =>
  axios.get(`${API}/dashboard/score/${sessionId}`);

export const getDelegateDetail = (userId) =>
  axios.get(`${API}/dashboard/delegate/${userId}`);

export const getDelegates = () => axios.get(`${API}/dashboard/delegates`);