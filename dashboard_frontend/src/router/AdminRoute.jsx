import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import useAuthStore from '../store/authStore';

const AdminRoute = ({ children }) => {
  const role = useAuthStore((state) => state.role);
  const loading = useAuthStore((state) => state.loading);
  const location = useLocation();

  if (loading) {
    // You can replace this with a loading spinner
    return <div>Loading...</div>;
  }
  
  if (role !== 'admin') {
      return <Navigate to="/overview" state={{ from: location }} replace />;
  }

  return children;
};

export default AdminRoute;
