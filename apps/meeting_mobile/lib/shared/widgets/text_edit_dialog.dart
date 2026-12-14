import 'package:flutter/material.dart';

Future<String?> editText(
  BuildContext context,
  String title, {
  String value = '',
  String hint = '',
  int lines = 4,
}) async {
  final controller = TextEditingController(text: value);
  final result = await showDialog<String>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: TextField(
        controller: controller,
        autofocus: true,
        minLines: lines,
        maxLines: lines + 3,
        decoration: InputDecoration(hintText: hint),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('取消'),
        ),
        FilledButton(
          onPressed: () {
            if (controller.text.trim().isNotEmpty) {
              Navigator.pop(context, controller.text.trim());
            }
          },
          child: const Text('保存'),
        ),
      ],
    ),
  );
  // The route transition may still own its TextField for a frame.
  Future.delayed(const Duration(seconds: 1), controller.dispose);
  return result;
}
