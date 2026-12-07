import { z } from 'zod';

export const registerStudentSchema = z.object({
  fullName: z.string().trim().min(2).max(100),
  email: z.string().trim().email('Please enter a valid email address').max(254),
  password: z.string().min(10, 'Password must be at least 10 characters').max(128),
  college: z.string().trim().min(2).max(150),
  contactNumber: z.string().trim().min(8).max(30),
});

export const registerProviderSchema = z.object({
  organizationName: z.string().trim().min(2).max(150),
  email: z.string().trim().email('Please enter a valid email address').max(254),
  password: z.string().min(10, 'Password must be at least 10 characters').max(128),
  organizationType: z.string().trim().min(2).max(100),
  address: z.string().trim().min(5).max(300),
  contactNumber: z.string().trim().min(8).max(30),
});

export const registerRecipientSchema = z.object({
  organizationName: z.string().trim().min(2).max(150),
  email: z.string().trim().email('Please enter a valid email address').max(254),
  password: z.string().min(10, 'Password must be at least 10 characters').max(128),
  organizationType: z.string().trim().min(2).max(100),
  address: z.string().trim().min(5).max(300),
  contactNumber: z.string().trim().min(8).max(30),
});

export const loginSchema = z.object({
  email: z.string().trim().email('Please enter a valid email address').max(254),
  password: z.string().min(1, 'Password is required').max(128),
});

export const mealFeedbackSchema = z.object({
  providerId: z.string().uuid('Valid provider ID is required'),
  mealType: z.enum(['BREAKFAST', 'LUNCH', 'SNACKS', 'DINNER']),
  dishName: z.string().min(2, 'Dish name is required'),
  rating: z.number().int().min(1).max(5),
  tasteRating: z.number().int().min(1).max(5).default(3),
  portionSize: z.enum(['TOO_LITTLE', 'JUST_RIGHT', 'TOO_MUCH']),
  hadLeftover: z.boolean().default(false),
  leftoverQuantityKg: z.number().min(0).max(50).optional().nullable(),
  wasteObservation: z.enum(['NONE', 'LITTLE', 'A_LOT', 'NOT_SURE']).default('NONE'),
  suggestion: z.string().max(1000).optional().nullable(),
});

export const wasteRecordSchema = z.object({
  wasteType: z.enum(['PLATE_WASTE', 'UNSERVED_SURPLUS']),
  mealType: z.enum(['BREAKFAST', 'LUNCH', 'SNACKS', 'DINNER']),
  dishName: z.string().optional().nullable(),
  quantityKg: z.number().positive('Quantity must be greater than zero'),
  recordDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Date must be in YYYY-MM-DD format'),
  notes: z.string().max(500).optional().nullable(),
});

export const dailyMealSchema = z.object({
  mealDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Date must be in YYYY-MM-DD format'),
  mealType: z.enum(['BREAKFAST', 'LUNCH', 'SNACKS', 'DINNER']),
  menu: z.string().min(2, 'Menu or dish name is required'),
  expectedAttendance: z.number().int().positive('Expected attendance must be positive'),
  actualAttendance: z.number().int().nonnegative('Actual attendance cannot be negative'),
  preparedKg: z.number().positive('Quantity prepared must be greater than zero'),
  plateWasteKg: z.number().nonnegative().default(0),
  surplusKg: z.number().nonnegative().default(0),
  notes: z.string().max(500).optional().nullable(),
}).refine((data) => data.actualAttendance <= data.expectedAttendance, {
  message: 'Actual attendance cannot exceed expected attendance',
  path: ['actualAttendance'],
}).refine((data) => data.plateWasteKg + data.surplusKg <= data.preparedKg, {
  message: 'Plate waste plus unserved surplus cannot exceed food prepared',
  path: ['preparedKg'],
});

export const surplusFoodSchema = z.object({
  foodName: z.string().min(2, 'Food name is required'),
  category: z.string().min(2, 'Category is required'),
  quantityAvailable: z.number().positive('Quantity available must be positive'),
  unit: z.string().min(1, 'Unit (kg, portions, packets) is required'),
  preparationTime: z.string().min(2, 'Preparation time is required'),
  collectionDeadline: z.string().min(2, 'Collection deadline is required'),
  pickupAddress: z.string().min(5, 'Pickup address is required'),
  storageInstructions: z.string().max(500).optional().nullable(),
  safetyConfirmed: z.boolean().refine((val) => val === true, {
    message: 'Food safety check must be confirmed before publishing listing',
  }),
});

export const foodRequestSchema = z.object({
  surplusFoodId: z.string().uuid('Valid listing ID is required'),
  requestedQuantity: z.number().positive('Requested quantity must be greater than zero'),
  message: z.string().max(500).optional().nullable(),
});

export const updateRequestStatusSchema = z.object({
  status: z.enum(['ACCEPTED', 'REJECTED', 'COLLECTED', 'CANCELLED']),
  rejectionReason: z.string().max(500).optional().nullable(),
});

export const smartPlanningSchema = z.object({
  mealType: z.enum(['BREAKFAST', 'LUNCH', 'SNACKS', 'DINNER']),
  expectedStudents: z.number().int().positive('Expected students must be greater than zero'),
  portionSizeGrams: z.number().positive('Portion size in grams must be greater than zero').default(350),
});
