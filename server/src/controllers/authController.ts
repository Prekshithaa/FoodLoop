import { Request, Response, NextFunction } from 'express';
import {
  registerStudent,
  registerProvider,
  registerRecipient,
  loginUser,
  getCurrentUser,
} from '../services/authService';

const COOKIE_OPTIONS = {
  httpOnly: true,
  secure: process.env.NODE_ENV === 'production',
  sameSite: 'lax' as const,
  maxAge: 7 * 24 * 60 * 60 * 1000, // 7 days
};

export async function handleRegisterStudent(req: Request, res: Response, next: NextFunction) {
  try {
    const result = await registerStudent(req.body);
    res.cookie('foodloop_token', result.token, COOKIE_OPTIONS);
    return res.status(201).json({
      success: true,
      message: 'Student registered successfully',
      data: result.user,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleRegisterProvider(req: Request, res: Response, next: NextFunction) {
  try {
    const result = await registerProvider(req.body);
    res.cookie('foodloop_token', result.token, COOKIE_OPTIONS);
    return res.status(201).json({
      success: true,
      message: 'Food Provider registered successfully',
      data: result.user,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleRegisterRecipient(req: Request, res: Response, next: NextFunction) {
  try {
    const result = await registerRecipient(req.body);
    res.cookie('foodloop_token', result.token, COOKIE_OPTIONS);
    return res.status(201).json({
      success: true,
      message: 'Recipient Organization registered successfully',
      data: result.user,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleLogin(req: Request, res: Response, next: NextFunction) {
  try {
    const result = await loginUser(req.body);
    res.cookie('foodloop_token', result.token, COOKIE_OPTIONS);
    return res.status(200).json({
      success: true,
      message: 'Login successful',
      data: result.user,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleLogout(req: Request, res: Response) {
  res.clearCookie('foodloop_token', COOKIE_OPTIONS);
  return res.status(200).json({
    success: true,
    message: 'Logged out successfully',
  });
}

export async function handleGetMe(req: Request, res: Response, next: NextFunction) {
  try {
    if (!req.user) {
      return res.status(401).json({ success: false, message: 'Not authenticated' });
    }
    const user = await getCurrentUser(req.user.id);
    return res.status(200).json({
      success: true,
      data: user,
    });
  } catch (error) {
    next(error);
  }
}
