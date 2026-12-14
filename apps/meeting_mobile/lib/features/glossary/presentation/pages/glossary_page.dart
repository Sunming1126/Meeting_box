import 'package:flutter/material.dart';
import '../../../../core/storage/app_database.dart';
import '../../data/glossary_repository.dart';
import '../../domain/glossary_entry.dart';

class GlossaryPage extends StatefulWidget {
  const GlossaryPage({super.key, required this.db});
  final AppDatabase db;
  @override
  State<GlossaryPage> createState() => _GlossaryPageState();
}

class _GlossaryPageState extends State<GlossaryPage> {
  List<GlossaryEntry> entries = [];
  GlossaryRepository get repo => GlossaryRepository(widget.db);
  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    final list = await repo.list();
    if (mounted) setState(() => entries = list);
  }

  Future<void> edit([GlossaryEntry? entry]) async {
    final canonical = TextEditingController(text: entry?.canonical);
    final variants = TextEditingController(text: entry?.variants.join('，'));
    final category = TextEditingController(text: entry?.category ?? '行业词');
    final note = TextEditingController(text: entry?.note);
    final save = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(entry == null ? '添加词条' : '修改词条'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: canonical,
                decoration: const InputDecoration(labelText: '正确写法'),
              ),
              TextField(
                controller: variants,
                decoration: const InputDecoration(labelText: '明确错词，以逗号分隔'),
              ),
              TextField(
                controller: category,
                decoration: const InputDecoration(
                  labelText: '类别：人名 / 产品名 / 行业词',
                ),
              ),
              TextField(
                controller: note,
                decoration: const InputDecoration(labelText: '备注'),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('保存'),
          ),
        ],
      ),
    );
    if (save == true) {
      try {
        await repo.save(
          id: entry?.id,
          canonical: canonical.text,
          variants: variants.text.split(RegExp('[,，\\n]')),
          category: category.text,
          note: note.text,
          enabled: entry?.enabled ?? true,
          expectedRevision: entry?.revision,
        );
        await reload();
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(
            context,
          ).showSnackBar(SnackBar(content: Text('$e')));
        }
      }
    }
    Future.delayed(const Duration(seconds: 1), () {
      canonical.dispose();
      variants.dispose();
      category.dispose();
      note.dispose();
    });
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('个人词库')),
    floatingActionButton: FloatingActionButton(
      onPressed: () => edit(),
      child: const Icon(Icons.add),
    ),
    body: ListView(
      children: [
        const Padding(
          padding: EdgeInsets.all(20),
          child: Text('仅在本机保存。历史逐字稿需先预览再应用；不根据相似发音猜测人名。'),
        ),
        for (final entry in entries)
          ListTile(
            title: Text(entry.canonical),
            subtitle: Text(
              '${entry.category} · ${entry.variants.join('、')}\n${entry.note}',
            ),
            onTap: () => edit(entry),
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Switch(
                  value: entry.enabled,
                  onChanged: (value) async {
                    try {
                      await repo.save(
                        id: entry.id,
                        canonical: entry.canonical,
                        variants: entry.variants,
                        category: entry.category,
                        note: entry.note,
                        enabled: value,
                        expectedRevision: entry.revision,
                      );
                      await reload();
                    } catch (e) {
                      if (context.mounted) {
                        ScaffoldMessenger.of(
                          context,
                        ).showSnackBar(SnackBar(content: Text('$e')));
                      }
                    }
                  },
                ),
                IconButton(
                  tooltip: '删除词条',
                  onPressed: () async {
                    await repo.remove(entry.id);
                    await reload();
                  },
                  icon: const Icon(Icons.delete_outline),
                ),
              ],
            ),
          ),
      ],
    ),
  );
}
