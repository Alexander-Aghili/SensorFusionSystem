#ifndef SSATC_MATRIX_H
#define SSATC_MATRIX_H

#include <stdbool.h>

#define SSATC_STATE_DIM 6
#define SSATC_MEAS_DIM 3
#define SSATC_MATRIX_SINGULAR_EPS 1e-12

typedef struct {
    double data[SSATC_STATE_DIM][SSATC_STATE_DIM];
} Matrix6x6;

typedef struct {
    double data[SSATC_MEAS_DIM][SSATC_MEAS_DIM];
} Matrix3x3;

typedef struct {
    double data[SSATC_STATE_DIM][SSATC_MEAS_DIM];
} Matrix6x3;

typedef struct {
    double data[SSATC_MEAS_DIM][SSATC_STATE_DIM];
} Matrix3x6;

typedef struct {
    double data[SSATC_STATE_DIM];
} Vector6;

typedef struct {
    double data[SSATC_MEAS_DIM];
} Vector3;

void matrix3x3_set_identity(Matrix3x3 *m);
void matrix3x3_set_zero(Matrix3x3 *m);
void matrix3x3_copy(Matrix3x3 *dest, const Matrix3x3 *src);
void matrix3x3_add(Matrix3x3 *dest, const Matrix3x3 *src);
void matrix3x3_sub(Matrix3x3 *dest, const Matrix3x3 *src);
void matrix3x3_mul(Matrix3x3 *dest, const Matrix3x3 *a, const Matrix3x3 *b);
void matrix3x3_mul_scalar(Matrix3x3 *dest, double scalar);
double matrix3x3_determinant(const Matrix3x3 *m);
bool matrix3x3_inverse(Matrix3x3 *dest, const Matrix3x3 *m);
void matrix3x3_mul_vector3(Vector3 *dest, const Matrix3x3 *m,
                           const Vector3 *v);
double matrix3x3_quadratic_form(const Matrix3x3 *m, const Vector3 *v);

void matrix6x6_set_identity(Matrix6x6 *m);
void matrix6x6_set_zero(Matrix6x6 *m);
void matrix6x6_copy(Matrix6x6 *dest, const Matrix6x6 *src);
void matrix6x6_add(Matrix6x6 *dest, const Matrix6x6 *src);
void matrix6x6_sub(Matrix6x6 *dest, const Matrix6x6 *src);
void matrix6x6_mul(Matrix6x6 *dest, const Matrix6x6 *a, const Matrix6x6 *b);
void matrix6x6_mul_scalar(Matrix6x6 *dest, double scalar);
void matrix6x6_mul_vector6(Vector6 *dest, const Matrix6x6 *m,
                           const Vector6 *v);

void matrix6x3_set_zero(Matrix6x3 *m);
void matrix6x3_copy(Matrix6x3 *dest, const Matrix6x3 *src);
void matrix6x3_add(Matrix6x3 *dest, const Matrix6x3 *src);
void matrix6x3_sub(Matrix6x3 *dest, const Matrix6x3 *src);
void matrix6x3_mul_scalar(Matrix6x3 *dest, double scalar);
void matrix6x3_transpose(Matrix3x6 *dest, const Matrix6x3 *m);
void matrix6x3_mul_vector3(Vector6 *dest, const Matrix6x3 *m,
                           const Vector3 *v);

void matrix3x6_set_zero(Matrix3x6 *m);
void matrix3x6_copy(Matrix3x6 *dest, const Matrix3x6 *src);
void matrix3x6_add(Matrix3x6 *dest, const Matrix3x6 *src);
void matrix3x6_sub(Matrix3x6 *dest, const Matrix3x6 *src);
void matrix3x6_mul_scalar(Matrix3x6 *dest, double scalar);
void matrix3x6_transpose(Matrix6x3 *dest, const Matrix3x6 *m);
void matrix3x6_mul_vector6(Vector3 *dest, const Matrix3x6 *m,
                           const Vector6 *v);

void matrix6x3_mul_3x6(Matrix6x6 *dest, const Matrix6x3 *a,
                       const Matrix3x6 *b);
void matrix3x6_mul_6x3(Matrix3x3 *dest, const Matrix3x6 *a,
                       const Matrix6x3 *b);
void matrix6x6_mul_6x3(Matrix6x3 *dest, const Matrix6x6 *a,
                       const Matrix6x3 *b);
void matrix3x6_mul_6x6(Matrix3x6 *dest, const Matrix3x6 *a,
                       const Matrix6x6 *b);
void matrix6x3_mul_3x3(Matrix6x3 *dest, const Matrix6x3 *a,
                       const Matrix3x3 *b);

void vector3_sub(Vector3 *dest, const Vector3 *a, const Vector3 *b);
void vector6_add(Vector6 *dest, const Vector6 *a, const Vector6 *b);

#endif
